// Uploads and previews the signed-in user's dashboard profile picture.
document.addEventListener("DOMContentLoaded", () => {
    const changeButton = document.getElementById("avatarChangeButton");
    const fileInput = document.getElementById("avatarFileInput");
    const avatarImage = document.getElementById("dashboardAvatarImage");
    const fallback = document.getElementById("dashboardAvatarFallback");
    const status = document.getElementById("avatarUploadStatus");
    if (!changeButton || !fileInput || !avatarImage || !fallback || !status) return;

    const maxFileSize = 2 * 1024 * 1024;
    const allowedTypes = new Set(["image/png", "image/jpeg", "image/webp"]);

    changeButton.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", async () => {
        const file = fileInput.files[0];
        if (!file) return;

        if (!allowedTypes.has(file.type)) {
            status.textContent = "Choose a PNG, JPG, JPEG, or WEBP image.";
            fileInput.value = "";
            return;
        }
        if (file.size < 1 || file.size > maxFileSize) {
            status.textContent = "Avatar images must be 2 MB or smaller.";
            fileInput.value = "";
            return;
        }

        const formData = new FormData();
        formData.append("avatar", file);
        changeButton.disabled = true;
        changeButton.setAttribute("aria-busy", "true");
        status.textContent = "Uploading photo...";

        try {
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
        } catch (error) {
            status.textContent = error.message || "Could not update your profile picture.";
        } finally {
            changeButton.disabled = false;
            changeButton.removeAttribute("aria-busy");
            fileInput.value = "";
        }
    });
});
