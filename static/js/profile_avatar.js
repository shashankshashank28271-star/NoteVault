// Edits and uploads the signed-in user's profile picture.
document.addEventListener("DOMContentLoaded", () => {
    const changeButton = document.getElementById("avatarChangeButton");
    const fileInput = document.getElementById("avatarFileInput");
    const avatarImage = document.getElementById("dashboardAvatarImage");
    const fallback = document.getElementById("dashboardAvatarFallback");
    const status = document.getElementById("avatarUploadStatus");
    const modal = document.getElementById("avatarCropModal");
    const preview = document.getElementById("avatarCropPreview");
    const zoomSlider = document.getElementById("avatarCropZoom");
    const zoomValue = document.getElementById("avatarCropZoomValue");
    const rotateButton = document.getElementById("avatarCropRotate");
    const changePhotoButton = document.getElementById("avatarCropChangePhoto");
    const resetButton = document.getElementById("avatarCropReset");
    const cancelButton = document.getElementById("avatarCropCancel");
    const saveButton = document.getElementById("avatarCropSave");
    const actionMenu = document.querySelector("[data-avatar-action-menu]");
    if (
        !changeButton || !fileInput || !avatarImage || !fallback || !status
        || !modal || !preview || !zoomSlider || !zoomValue || !rotateButton
        || !changePhotoButton || !resetButton || !cancelButton || !saveButton
        || !actionMenu
    ) return;

    document.body.appendChild(modal);

    const outputSize = 512;
    const maxFileSize = 2 * 1024 * 1024;
    const allowedTypes = new Set(["image/png", "image/jpeg", "image/webp"]);
    const context = preview.getContext("2d");
    if (!context) {
        status.textContent = "Your browser could not open the photo editor.";
        return;
    }

    let sourceImage = null;
    let sourceUrl = null;
    let revokeSourceUrl = false;
    let offsetX = 0;
    let offsetY = 0;
    let rotation = 0;
    const activePointers = new Map();
    let dragPointerId = null;
    let lastPointer = null;
    let pinchStart = null;
    let uploadInProgress = false;

    const hasCurrentPhoto = () => (
        !avatarImage.hidden
        && Boolean(avatarImage.currentSrc || avatarImage.src)
    );

    const hideActionMenu = () => {
        actionMenu.hidden = true;
        changeButton.setAttribute("aria-expanded", "false");
    };

    const showActionMenu = () => {
        actionMenu.hidden = false;
        changeButton.setAttribute("aria-expanded", "true");
        actionMenu.querySelector("[data-avatar-action='edit']")?.focus();
    };

    const orientedDimensions = (image = sourceImage) => {
        if (!image) return { width: 0, height: 0 };
        const sideways = Math.abs(rotation % 2) === 1;
        return sideways
            ? { width: image.naturalHeight, height: image.naturalWidth }
            : { width: image.naturalWidth, height: image.naturalHeight };
    };

    const imageScale = () => {
        const dimensions = orientedDimensions();
        return Math.max(
            outputSize / dimensions.width,
            outputSize / dimensions.height
        ) * Number(zoomSlider.value);
    };

    const drawImage = (targetContext, size) => {
        if (!sourceImage) return;
        const dimensions = orientedDimensions();
        const scale = Math.max(size / dimensions.width, size / dimensions.height)
            * Number(zoomSlider.value);
        const width = sourceImage.naturalWidth * scale;
        const height = sourceImage.naturalHeight * scale;
        targetContext.save();
        targetContext.translate(size / 2 + offsetX, size / 2 + offsetY);
        targetContext.rotate(rotation * Math.PI / 2);
        targetContext.drawImage(sourceImage, -width / 2, -height / 2, width, height);
        targetContext.restore();
    };

    const drawPreview = () => {
        if (!sourceImage) return;
        context.clearRect(0, 0, outputSize, outputSize);
        context.fillStyle = "#F8F5ED";
        context.fillRect(0, 0, outputSize, outputSize);
        drawImage(context, outputSize);
        zoomValue.textContent = `${Number(zoomSlider.value).toFixed(2).replace(/0$/, "")}×`;
    };

    const clampOffsets = () => {
        if (!sourceImage) return;
        const dimensions = orientedDimensions();
        const scale = imageScale();
        const width = dimensions.width * scale;
        const height = dimensions.height * scale;
        const maxOffsetX = Math.max(0, (width - outputSize) / 2);
        const maxOffsetY = Math.max(0, (height - outputSize) / 2);
        offsetX = Math.max(-maxOffsetX, Math.min(maxOffsetX, offsetX));
        offsetY = Math.max(-maxOffsetY, Math.min(maxOffsetY, offsetY));
    };

    const setZoom = (value) => {
        const minimum = Number(zoomSlider.min);
        const maximum = Number(zoomSlider.max);
        const step = Number(zoomSlider.step) || 0.05;
        const boundedValue = Math.max(minimum, Math.min(maximum, Number(value)));
        const steppedValue = minimum
            + Math.round((boundedValue - minimum) / step) * step;
        zoomSlider.value = steppedValue.toFixed(2);
        clampOffsets();
        drawPreview();
    };

    const resetEditor = () => {
        offsetX = 0;
        offsetY = 0;
        rotation = 0;
        zoomSlider.value = "1";
        clampOffsets();
        drawPreview();
    };

    const releaseSource = () => {
        sourceImage = null;
        if (revokeSourceUrl && sourceUrl) URL.revokeObjectURL(sourceUrl);
        sourceUrl = null;
        revokeSourceUrl = false;
    };

    const closeModal = () => {
        if (uploadInProgress) return;
        modal.hidden = true;
        document.body.classList.remove("avatar-crop-open");
        releaseSource();
        fileInput.value = "";
        changeButton.focus();
    };

    const loadImage = (url, { cors = false, revoke = false } = {}) => (
        new Promise((resolve, reject) => {
            const image = new Image();
            if (cors) image.crossOrigin = "anonymous";
            image.onload = () => {
                if (!image.naturalWidth || !image.naturalHeight) {
                    reject(new Error("This photo could not be opened for editing."));
                    return;
                }
                releaseSource();
                sourceImage = image;
                sourceUrl = url;
                revokeSourceUrl = revoke;
                offsetX = 0;
                offsetY = 0;
                rotation = 0;
                zoomSlider.value = "1";
                clampOffsets();
                drawPreview();
                modal.hidden = false;
                document.body.classList.add("avatar-crop-open");
                cancelButton.focus();
                resolve();
            };
            image.onerror = () => reject(new Error(
                cors
                    ? "This stored photo can't be edited because its storage permissions block canvas access. Upload a new photo instead."
                    : "The selected file could not be opened as an image."
            ));
            image.src = url;
        })
    );

    const openEditor = async (file) => {
        if (!allowedTypes.has(file.type)) {
            status.textContent = "Choose a PNG, JPG, JPEG, or WEBP image.";
            fileInput.value = "";
            return;
        }
        if (file.size > maxFileSize) {
            status.textContent = "Choose an image smaller than 2 MB.";
            fileInput.value = "";
            return;
        }
        const nextUrl = URL.createObjectURL(file);
        try {
            await loadImage(nextUrl, { revoke: true });
            status.textContent = "";
        } catch (error) {
            URL.revokeObjectURL(nextUrl);
            status.textContent = error.message;
            fileInput.value = "";
        }
    };

    const openCurrentPhotoEditor = async () => {
        const currentUrl = avatarImage.currentSrc || avatarImage.src;
        if (!currentUrl || !hasCurrentPhoto()) {
            fileInput.click();
            return;
        }
        status.textContent = "Loading your current photo...";
        try {
            await loadImage(currentUrl, { cors: true });
            status.textContent = "";
        } catch (error) {
            status.textContent = error.message;
        }
    };

    const cacheBust = (url) => {
        try {
            const parsed = new URL(url, window.location.href);
            parsed.searchParams.set("t", String(Date.now()));
            return parsed.href;
        } catch {
            const separator = url.includes("?") ? "&" : "?";
            return `${url}${separator}t=${Date.now()}`;
        }
    };

    changeButton.addEventListener("click", () => {
        if (!hasCurrentPhoto()) {
            hideActionMenu();
            fileInput.click();
            return;
        }
        if (actionMenu.hidden) showActionMenu();
        else hideActionMenu();
    });

    actionMenu.addEventListener("click", async (event) => {
        const action = event.target.closest("[data-avatar-action]");
        if (!action) return;
        event.preventDefault();
        const selectedAction = action.dataset.avatarAction;
        hideActionMenu();
        if (selectedAction === "edit") await openCurrentPhotoEditor();
        if (selectedAction === "upload") fileInput.click();
    });

    document.addEventListener("pointerdown", (event) => {
        if (
            !actionMenu.hidden
            && !actionMenu.contains(event.target)
            && !changeButton.contains(event.target)
        ) hideActionMenu();
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !actionMenu.hidden) {
            hideActionMenu();
            changeButton.focus();
        }
    });

    fileInput.addEventListener("change", () => {
        const file = fileInput.files[0];
        if (!file) return;
        openEditor(file);
        fileInput.value = "";
    });

    changePhotoButton.addEventListener("click", () => fileInput.click());
    zoomSlider.addEventListener("input", () => setZoom(zoomSlider.value));
    rotateButton.addEventListener("click", () => {
        rotation = (rotation + 1) % 4;
        clampOffsets();
        drawPreview();
    });
    resetButton.addEventListener("click", resetEditor);

    const pointerDistance = (first, second) => Math.hypot(
        second.x - first.x,
        second.y - first.y,
    );

    const startPinch = () => {
        const [first, second] = Array.from(activePointers.values()).slice(0, 2);
        if (!first || !second) return;
        pinchStart = {
            distance: Math.max(1, pointerDistance(first, second)),
            zoom: Number(zoomSlider.value),
        };
        dragPointerId = null;
        lastPointer = null;
    };

    preview.addEventListener("pointerdown", (event) => {
        if (!sourceImage || uploadInProgress || event.button !== 0) return;
        event.preventDefault();
        activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
        preview.setPointerCapture(event.pointerId);
        if (activePointers.size === 1) {
            dragPointerId = event.pointerId;
            lastPointer = { x: event.clientX, y: event.clientY };
        } else if (activePointers.size === 2) {
            startPinch();
        }
    });

    preview.addEventListener("pointermove", (event) => {
        if (!activePointers.has(event.pointerId)) return;
        const currentPointer = { x: event.clientX, y: event.clientY };
        activePointers.set(event.pointerId, currentPointer);

        if (activePointers.size >= 2 && pinchStart) {
            const [first, second] = Array.from(activePointers.values()).slice(0, 2);
            setZoom(
                pinchStart.zoom
                * pointerDistance(first, second)
                / pinchStart.distance,
            );
            return;
        }

        if (event.pointerId !== dragPointerId || !lastPointer) return;
        const previewBounds = preview.getBoundingClientRect();
        const scale = outputSize / previewBounds.width;
        offsetX += (currentPointer.x - lastPointer.x) * scale;
        offsetY += (currentPointer.y - lastPointer.y) * scale;
        lastPointer = currentPointer;
        clampOffsets();
        drawPreview();
    });

    const finishPointer = (event) => {
        if (!activePointers.delete(event.pointerId)) return;
        if (activePointers.size >= 2) {
            startPinch();
            return;
        }
        pinchStart = null;
        if (activePointers.size === 1) {
            const [[pointerId, point]] = activePointers.entries();
            dragPointerId = pointerId;
            lastPointer = { ...point };
            return;
        }
        dragPointerId = null;
        lastPointer = null;
    };

    preview.addEventListener("pointerup", finishPointer);
    preview.addEventListener("pointercancel", finishPointer);
    preview.addEventListener("lostpointercapture", finishPointer);
    preview.addEventListener("wheel", (event) => {
        if (!sourceImage || uploadInProgress) return;
        event.preventDefault();
        setZoom(Number(zoomSlider.value) - event.deltaY * 0.002);
    }, { passive: false });

    modal.querySelectorAll("[data-avatar-crop-close]").forEach((button) => {
        button.addEventListener("click", closeModal);
    });
    cancelButton.addEventListener("click", closeModal);
    modal.addEventListener("keydown", (event) => {
        if (event.key === "Escape") closeModal();
    });

    const createCroppedFile = async () => {
        const output = document.createElement("canvas");
        output.width = outputSize;
        output.height = outputSize;
        const outputContext = output.getContext("2d");
        if (!outputContext || !sourceImage) {
            throw new Error("Could not prepare the cropped profile picture.");
        }
        outputContext.fillStyle = "#F8F5ED";
        outputContext.fillRect(0, 0, outputSize, outputSize);
        const drawCircularCrop = () => {
            outputContext.save();
            outputContext.beginPath();
            outputContext.arc(
                outputSize / 2,
                outputSize / 2,
                outputSize / 2,
                0,
                Math.PI * 2,
            );
            outputContext.clip();
            drawImage(outputContext, outputSize);
            outputContext.restore();
        };
        drawCircularCrop();

        const jpegBlob = await new Promise((resolve) => {
            output.toBlob(resolve, "image/jpeg", 0.82);
        });
        if (!jpegBlob) {
            throw new Error("Could not export the cropped profile picture.");
        }
        if (jpegBlob.size > maxFileSize) {
            throw new Error("The cropped picture is too large to upload. Try a different photo.");
        }
        return new File([jpegBlob], "avatar.jpg", { type: "image/jpeg" });
    };

    saveButton.addEventListener("click", async () => {
        if (!sourceImage || uploadInProgress) return;
        uploadInProgress = true;
        saveButton.disabled = true;
        cancelButton.disabled = true;
        rotateButton.disabled = true;
        resetButton.disabled = true;
        changePhotoButton.disabled = true;
        saveButton.setAttribute("aria-busy", "true");
        saveButton.textContent = "Preparing photo...";
        status.textContent = "Preparing your profile picture...";

        try {
            const croppedFile = await createCroppedFile();
            const formData = new FormData();
            formData.append("avatar", croppedFile);
            changeButton.disabled = true;
            changeButton.setAttribute("aria-busy", "true");
            status.textContent = "Uploading photo...";
            saveButton.textContent = "Uploading...";

            const response = await fetch("/profile/avatar", {
                method: "POST",
                body: formData,
            });
            const result = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(
                    result.error
                    || `Could not upload your profile picture (HTTP ${response.status}).`,
                );
            }
            if (!result.success || !result.avatar_url) {
                throw new Error(result.error || "Could not update your profile picture.");
            }

            const updatedUrl = cacheBust(result.avatar_url);
            document.querySelectorAll(".profile-avatar-image").forEach((image) => {
                image.src = updatedUrl;
                image.hidden = false;
            });
            document.querySelectorAll(".profile-avatar-fallback").forEach((element) => {
                element.hidden = true;
            });
            status.textContent = "Profile picture updated.";
            window.noteVaultToast?.("Profile picture updated.", "success");
            modal.hidden = true;
            document.body.classList.remove("avatar-crop-open");
            releaseSource();
            fileInput.value = "";
            changeButton.focus();
        } catch (error) {
            const message = String(error.message || "");
            status.textContent = error.name === "SecurityError"
                ? "This stored photo can't be edited because its storage permissions block canvas export. Upload a new photo instead."
                : error.name === "TypeError"
                    || /^(load failed|failed to fetch|networkerror)$/i.test(message)
                    ? "Could not reach the profile photo service. Check your connection and try again."
                    : message || "Could not update your profile picture.";
            window.noteVaultToast?.(status.textContent, "error");
        } finally {
            uploadInProgress = false;
            saveButton.disabled = false;
            cancelButton.disabled = false;
            rotateButton.disabled = false;
            resetButton.disabled = false;
            changePhotoButton.disabled = false;
            saveButton.removeAttribute("aria-busy");
            saveButton.textContent = "Save & Upload";
            changeButton.disabled = false;
            changeButton.removeAttribute("aria-busy");
        }
    });
});
