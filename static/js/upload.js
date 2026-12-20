// Browser-side PDF and DOCX upload flow to Supabase Storage.
// Changes here can affect file selection, upload progress, and note submission.

// CONTROLS: Handles the DOMContentLoaded event for the upload page.
document.addEventListener("DOMContentLoaded", () => {
    // CONTROLS: Keeps track of the upload form that collects note metadata.
    const form = document.getElementById("uploadForm");
    // CONTROLS: Keeps track of the area where students select or drop a file.
    const dropzone = document.getElementById("dropzone");
    // CONTROLS: Keeps track of the selected PDF or DOCX input.
    const fileInput = document.getElementById("pdfFileInput");
    // CONTROLS: Keeps track of the selected-file summary shown to the student.
    const fileInfo = document.getElementById("fileSelectedDisplay");
    const selectedFileType = document.getElementById("selectedFileType");
    const previewLink = document.getElementById("pdfPreviewLink");
    const removeFileButton = document.getElementById("removeSelectedFile");
    // CONTROLS: Keeps track of the selected kind of study material.
    const resourceType = document.getElementById("resourceTypeSelect");
    // CONTROLS: Keeps track of the optional exam-year form field.
    const examYearField = document.getElementById("examYearField");
    // CONTROLS: Keeps track of the selected exam year.
    const examYearSelect = document.getElementById("examYearSelect");
    // CONTROLS: Keeps track of the button that submits the note.
    const submitButton = document.getElementById("submitBtn");
    const submitButtonLabel = document.getElementById("submitBtnLabel");
    // CONTROLS: Keeps track of the upload progress display.
    const progress = document.getElementById("uploadProgress");
    // CONTROLS: Keeps track of the visual upload progress bar.
    const progressFill = document.getElementById("uploadProgressFill");
    // CONTROLS: Keeps track of the upload status text.
    const progressLabel = document.getElementById("uploadProgressLabel");
    const progressMessage = document.getElementById("uploadProgressMessage");
    const uploadStatus = document.getElementById("uploadStatus");
    const successState = document.getElementById("uploadSuccessState");
    // CONTROLS: Keeps track of the 25 MiB document size limit.
    const maxFileSize = 25 * 1024 * 1024;
    // CONTROLS: Keeps track of the original upload button text.
    const initialButtonLabel = submitButtonLabel.textContent.trim();
    // CONTROLS: Keeps track of whether a document upload is in progress.
    let submitting = false;
    let fileSizeExceeded = false;
    // CONTROLS: Keeps track of the Supabase object details returned after upload.
    let completedUpload = null;
    let previewUrl = null;

    // CONTROLS: Handles the click event for the upload page.
    dropzone.addEventListener("click", (event) => {
        if (!submitting && event.target !== fileInput) fileInput.click();
    });
    dropzone.addEventListener("keydown", (event) => {
        if (!submitting && (event.key === "Enter" || event.key === " ")) {
            event.preventDefault();
            fileInput.click();
        }
    });
    // CONTROLS: Handles the dragover event for the upload page.
    dropzone.addEventListener("dragover", (event) => {
        event.preventDefault();
        dropzone.classList.add("dragover");
    });
    // CONTROLS: Handles the dragleave event for the upload page.
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    // CONTROLS: Handles the drop event for the upload page.
    dropzone.addEventListener("drop", (event) => {
        event.preventDefault();
        dropzone.classList.remove("dragover");
        if (submitting) return;
        if (event.dataTransfer.files.length) {
            fileInput.files = event.dataTransfer.files;
            showFile();
        }
    });
    fileInput.addEventListener("change", showFile);
    removeFileButton.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (submitting) return;
        fileInput.value = "";
        showFile();
        progress.hidden = true;
        setStatus("");
    });
    resourceType.addEventListener("change", toggleExamYear);
    toggleExamYear();

    // CONTROLS: Handles toggle exam year behavior for the upload page.
    function toggleExamYear() {
        examYearField.hidden = resourceType.value !== "PYQ Paper";
        if (examYearField.hidden) examYearSelect.value = "";
    }

    // CONTROLS: Handles show file behavior for the upload page.
    function showFile() {
        // CONTROLS: Keeps track of the file.
        const file = fileInput.files[0];
        completedUpload = null;
        if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
            previewUrl = null;
        }
        previewLink.hidden = true;
        previewLink.removeAttribute("href");
        if (!file) {
            fileInfo.hidden = true;
            return;
        }
        if (file.size > maxFileSize) {
            rejectOversizedFile(file);
            return;
        }
        fileSizeExceeded = false;
        submitButton.disabled = false;
        if (!/\.(pdf|docx)$/i.test(file.name) || file.size < 1) {
            setStatus("Choose a non-empty PDF or DOCX file.", "error");
            fileInput.value = "";
            fileInfo.hidden = true;
            return;
        }
        document.getElementById("selectedFileName").textContent = file.name;
        selectedFileType.textContent = /\.pdf$/i.test(file.name)
            ? "PDF document"
            : "Word document (DOCX)";
        document.getElementById("selectedFileSize").textContent = formatFileSize(file.size);
        if (/\.pdf$/i.test(file.name)) {
            previewUrl = URL.createObjectURL(file);
            previewLink.href = previewUrl;
            previewLink.hidden = false;
        }
        fileInfo.hidden = false;
        setStatus("");
    }

    function rejectOversizedFile(file) {
        const sizeInMb = (file.size / (1024 * 1024)).toFixed(2);
        fileSizeExceeded = true;
        fileInput.value = "";
        fileInfo.hidden = true;
        submitButton.disabled = true;
        setStatus(
            `This file is larger than 25 MB (${sizeInMb} MB). Please compress the file and upload it again.`,
            "warning"
        );
    }

    function formatFileSize(bytes) {
        if (bytes < 1024) return `${bytes} B`;
        if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
        return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    }

    function setStatus(message, state) {
        uploadStatus.textContent = message;
        uploadStatus.hidden = !message;
        uploadStatus.dataset.state = state || "info";
        uploadStatus.setAttribute(
            "role",
            state === "error" || state === "warning" ? "alert" : "status"
        );
    }

    // CONTROLS: Handles set busy behavior for the upload page.
    function setBusy(label) {
        submitButton.disabled = true;
        submitButtonLabel.textContent = label;
        submitButton.setAttribute("aria-busy", "true");
        removeFileButton.disabled = true;
        dropzone.setAttribute("aria-disabled", "true");
    }

    // CONTROLS: Handles lock form fields behavior for the upload page.
    function lockFormFields(locked) {
        // CONTROLS: Handles this browser interaction for the upload page.
        form.querySelectorAll("input, select, textarea").forEach((field) => {
            field.disabled = locked;
        });
    }

    // CONTROLS: Handles clear busy behavior for the upload page.
    function clearBusy() {
        submitting = false;
        lockFormFields(false);
        submitButton.disabled = false;
        submitButtonLabel.textContent = initialButtonLabel;
        submitButton.removeAttribute("aria-busy");
        removeFileButton.disabled = false;
        dropzone.removeAttribute("aria-disabled");
    }

    // CONTROLS: Handles set progress behavior for the upload page.
    function setProgress(percent, message) {
        // CONTROLS: Keeps track of the value.
        const value = Math.max(0, Math.min(100, Math.round(percent)));
        progress.hidden = false;
        progressFill.style.width = `${value}%`;
        progress.setAttribute("role", "progressbar");
        progress.setAttribute("aria-valuemin", "0");
        progress.setAttribute("aria-valuemax", "100");
        progress.setAttribute("aria-valuenow", String(value));
        progress.setAttribute("aria-valuetext", `${value}%`);
        progressLabel.textContent = `${value}%`;
        progressMessage.textContent = message;
    }

    // CONTROLS: Handles create upload url behavior for the upload page.
    async function createUploadUrl(file) {
        // CONTROLS: Keeps track of the response.
        const response = await fetch("/api/upload-url", {
            method: "POST",
            headers: {
                Accept: "application/json",
                "Content-Type": "application/json",
            },
            body: JSON.stringify({ file_name: file.name, file_size: file.size }),
        });
        // CONTROLS: Runs the result handler for the upload page.
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(result.error || `Could not prepare upload (HTTP ${response.status}).`);
        }
        if (
            typeof result.signed_url !== "string" ||
            typeof result.token !== "string" ||
            typeof result.storage_path !== "string"
        ) {
            throw new Error("Supabase did not return valid signed upload details.");
        }
        return result;
    }

    // CONTROLS: Handles upload to signed url behavior for the upload page.
    async function uploadToSignedUrl(file, signedUrl) {
        setProgress(0, "Uploading document...");
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open("PUT", signedUrl);
            xhr.setRequestHeader("Content-Type", file.type);
            xhr.setRequestHeader("x-upsert", "false");
            xhr.upload.addEventListener("progress", (event) => {
                if (!event.lengthComputable) return;
                const percent = (event.loaded / event.total) * 100;
                const value = Math.round(percent);
                setBusy(`Uploading ${value}%...`);
                setProgress(percent, "Uploading your document...");
            });
            xhr.addEventListener("load", () => {
                if (xhr.status < 200 || xhr.status >= 300) {
                    reject(new Error(
                        `Supabase upload failed (HTTP ${xhr.status}): ` +
                        (xhr.responseText || "No response body.")
                    ));
                    return;
                }
                setProgress(100, "Upload complete. Saving note details...");
                resolve();
            });
            xhr.addEventListener("error", () => {
                reject(new Error("The document could not be uploaded. Check your connection and try again."));
            });
            xhr.addEventListener("abort", () => {
                reject(new Error("The document upload was cancelled."));
            });
            xhr.send(file);
        });
    }

    // CONTROLS: Handles submit metadata behavior for the upload page.
    async function submitMetadata(storagePath, metadata) {
        metadata.set("storage_path", storagePath);
        setBusy("Saving note...");
        setProgress(100, "Upload complete. Saving note details...");
        // CONTROLS: Keeps track of the response.
        const response = await fetch(form.action, {
            method: "POST",
            headers: { Accept: "application/json" },
            body: metadata,
        });
        if (response.redirected) {
            const responsePath = new URL(response.url, window.location.href).pathname;
            if (/^\/notes\/\d+\/view$/.test(responsePath)) {
                form.hidden = true;
                successState.hidden = false;
                successState.focus();
                await new Promise((resolve) => window.setTimeout(resolve, 900));
            }
            window.location.assign(response.url);
            return;
        }
        const contentType = response.headers.get("content-type") || "";
        if (contentType.includes("application/json")) {
            const result = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(
                    result.error ||
                    `NoteVault could not save the uploaded document (HTTP ${response.status}).`
                );
            }
            throw new Error(result.error || "NoteVault could not save the uploaded document.");
        }
        // CONTROLS: Keeps track of the page.
        const page = new DOMParser().parseFromString(await response.text(), "text/html");
        // CONTROLS: Keeps track of the alert.
        const alert = page.querySelector(".flash-container .alert");
        if (alert) throw new Error(alert.textContent.trim());
        if (!response.ok) {
            throw new Error("NoteVault could not save the uploaded document.");
        }
        if (new URL(response.url).pathname !== new URL(form.action).pathname) {
            window.location.assign(response.url);
            return;
        }
        throw new Error("NoteVault could not save the uploaded document.");
    }

    // CONTROLS: Handles the submit event for the upload page.
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (submitting) return;
        if (fileSizeExceeded) return;
        // CONTROLS: Keeps track of the file.
        const file = fileInput.files[0];
        if (!file) {
            setStatus("Please select a PDF or DOCX file.", "error");
            dropzone.focus();
            return;
        }
        if (file.size > maxFileSize) {
            rejectOversizedFile(file);
            return;
        }
        if (!/\.(pdf|docx)$/i.test(file.name) || file.size < 1) {
            setStatus("Choose a non-empty PDF or DOCX file.", "error");
            return;
        }

        submitting = true;
        setStatus("");
        // CONTROLS: Keeps track of the metadata.
        const metadata = new FormData(form);
        metadata.delete("file");
        lockFormFields(true);
        setBusy("Preparing upload...");
        try {
            if (!completedUpload) {
                setBusy("Uploading 0%...");
                setProgress(0, "0%");
                // CONTROLS: Keeps track of the upload details.
                const uploadDetails = await createUploadUrl(file);
                await uploadToSignedUrl(file, uploadDetails.signed_url);
                completedUpload = { storagePath: uploadDetails.storage_path };
            }
            await submitMetadata(completedUpload.storagePath, metadata);
        } catch (error) {
            clearBusy();
            if (completedUpload) {
                setProgress(100, "Upload complete; note details need to be retried.");
            } else {
                setProgress(0, "Upload did not complete.");
            }
            setStatus(error.message || "Could not upload the document.", "error");
            window.noteVaultToast?.(error.message || "Could not upload the document.", "error");
        }
    });
});
