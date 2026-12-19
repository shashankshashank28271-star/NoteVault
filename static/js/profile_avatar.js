// Uploads and previews the signed-in user's dashboard profile picture.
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
    const resetButton = document.getElementById("avatarCropReset");
    const cancelButton = document.getElementById("avatarCropCancel");
    const saveButton = document.getElementById("avatarCropSave");
    if (
        !changeButton || !fileInput || !avatarImage || !fallback || !status
        || !modal || !preview || !zoomSlider || !zoomValue || !resetButton
        || !cancelButton || !saveButton
    ) return;

    document.body.appendChild(modal);

    const outputSize = 400;
    const maxFileSize = 2 * 1024 * 1024;
    const allowedTypes = new Set(["image/png", "image/jpeg", "image/webp"]);
    const context = preview.getContext("2d");
    if (!context) {
        status.textContent = "Your browser could not open the photo editor.";
        return;
    }

    let sourceImage = null;
    let sourceUrl = null;
    let offsetX = 0;
    let offsetY = 0;
    let dragging = false;
    let lastPointer = null;
    let uploadInProgress = false;

    changeButton.addEventListener("click", () => fileInput.click());

    const drawPreview = () => {
        if (!sourceImage) return;
        const zoom = Number(zoomSlider.value);
        const scale = Math.max(
            outputSize / sourceImage.naturalWidth,
            outputSize / sourceImage.naturalHeight
        ) * zoom;
        const width = sourceImage.naturalWidth * scale;
        const height = sourceImage.naturalHeight * scale;
        const centerX = outputSize / 2 + offsetX;
        const centerY = outputSize / 2 + offsetY;

        context.clearRect(0, 0, outputSize, outputSize);
        context.fillStyle = "#F8F5ED";
        context.fillRect(0, 0, outputSize, outputSize);
        context.drawImage(
            sourceImage,
            centerX - width / 2,
            centerY - height / 2,
            width,
            height
        );
        zoomValue.textContent = `${zoom.toFixed(1)}×`;
    };

    const closeModal = () => {
        if (uploadInProgress) return;
        modal.hidden = true;
        sourceImage = null;
        if (sourceUrl) URL.revokeObjectURL(sourceUrl);
        sourceUrl = null;
        fileInput.value = "";
        changeButton.focus();
    };

    const openEditor = (file) => {
        if (!allowedTypes.has(file.type)) {
            status.textContent = "Choose a PNG, JPG, JPEG, or WEBP image.";
            fileInput.value = "";
            return;
        }

        const nextUrl = URL.createObjectURL(file);
        const image = new Image();
        image.onload = () => {
            if (sourceUrl) URL.revokeObjectURL(sourceUrl);
            sourceUrl = nextUrl;
            sourceImage = image;
            offsetX = 0;
            offsetY = 0;
            zoomSlider.value = "1";
            drawPreview();
            status.textContent = "";
            modal.hidden = false;
            cancelButton.focus();
        };
        image.onerror = () => {
            URL.revokeObjectURL(nextUrl);
            status.textContent = "The selected file could not be opened as an image.";
            fileInput.value = "";
        };
        image.src = nextUrl;
    };

    const clampOffsets = () => {
        if (!sourceImage) return;
        const scale = Math.max(
            outputSize / sourceImage.naturalWidth,
            outputSize / sourceImage.naturalHeight
        ) * Number(zoomSlider.value);
        const width = sourceImage.naturalWidth * scale;
        const height = sourceImage.naturalHeight * scale;
        offsetX = Math.max(outputSize - width / 2, Math.min(width / 2 - outputSize, offsetX));
        offsetY = Math.max(outputSize - height / 2, Math.min(height / 2 - outputSize, offsetY));
    };

    fileInput.addEventListener("change", () => {
        const file = fileInput.files[0];
        if (!file) return;
        if (!allowedTypes.has(file.type)) {
            status.textContent = "Choose a PNG, JPG, JPEG, or WEBP image.";
            fileInput.value = "";
            return;
        }

        openEditor(file);
        fileInput.value = "";
    });

    zoomSlider.addEventListener("input", () => {
        clampOffsets();
        drawPreview();
    });

    resetButton.addEventListener("click", () => {
        zoomSlider.value = "1";
        offsetX = 0;
        offsetY = 0;
        drawPreview();
    });

    preview.addEventListener("pointerdown", (event) => {
        if (!sourceImage || uploadInProgress) return;
        dragging = true;
        lastPointer = { x: event.clientX, y: event.clientY };
        preview.setPointerCapture(event.pointerId);
    });

    preview.addEventListener("pointermove", (event) => {
        if (!dragging || !lastPointer) return;
        const scale = outputSize / preview.clientWidth;
        offsetX += (event.clientX - lastPointer.x) * scale;
        offsetY += (event.clientY - lastPointer.y) * scale;
        lastPointer = { x: event.clientX, y: event.clientY };
        clampOffsets();
        drawPreview();
    });

    preview.addEventListener("pointerup", () => {
        dragging = false;
        lastPointer = null;
    });
    preview.addEventListener("pointercancel", () => {
        dragging = false;
        lastPointer = null;
    });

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

        const zoom = Number(zoomSlider.value);
        const scale = Math.max(
            outputSize / sourceImage.naturalWidth,
            outputSize / sourceImage.naturalHeight
        ) * zoom;
        const width = sourceImage.naturalWidth * scale;
        const height = sourceImage.naturalHeight * scale;
        outputContext.fillStyle = "#F8F5ED";
        outputContext.fillRect(0, 0, outputSize, outputSize);
        outputContext.drawImage(
            sourceImage,
            outputSize / 2 + offsetX - width / 2,
            outputSize / 2 + offsetY - height / 2,
            width,
            height
        );

        for (const quality of [0.9, 0.78, 0.65, 0.5]) {
            const blob = await new Promise((resolve) => output.toBlob(resolve, "image/jpeg", quality));
            if (!blob) throw new Error("Could not export the cropped profile picture.");
            if (blob.size <= maxFileSize) {
                return new File([blob], "avatar.jpg", { type: "image/jpeg" });
            }
        }
        throw new Error("The cropped picture is too large to upload. Try a different photo.");
    };

    saveButton.addEventListener("click", async () => {
        if (!sourceImage || uploadInProgress) return;
        uploadInProgress = true;
        saveButton.disabled = true;
        cancelButton.disabled = true;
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
            if (!response.ok || !result.success || !result.avatar_url) {
                throw new Error(result.error || "Could not update your profile picture.");
            }

            avatarImage.src = result.avatar_url;
            avatarImage.hidden = false;
            fallback.hidden = true;
            status.textContent = "Profile picture updated.";
            uploadInProgress = false;
            modal.hidden = true;
            sourceImage = null;
            if (sourceUrl) URL.revokeObjectURL(sourceUrl);
            sourceUrl = null;
            fileInput.value = "";
            changeButton.focus();
        } catch (error) {
            status.textContent = error.message || "Could not update your profile picture.";
        } finally {
            uploadInProgress = false;
            saveButton.disabled = false;
            cancelButton.disabled = false;
            saveButton.removeAttribute("aria-busy");
            saveButton.textContent = "Save & Upload";
            changeButton.disabled = false;
            changeButton.removeAttribute("aria-busy");
        }
    });
});
