(() => {
    const normalizeGender = (value) => value === "girl" ? "girl" : "boy";

    const updateGenderControls = (gender) => {
        document.querySelectorAll("[data-gender-toggle] input[name='gender']")
            .forEach((input) => {
                input.value = gender;
            });
        document.querySelectorAll("[data-gender-choice], [data-mascot-choice]")
            .forEach((button) => {
                button.setAttribute(
                    "aria-pressed",
                    String(button.dataset.genderChoice === gender
                        || button.dataset.mascotChoice === gender)
                );
            });
        document.querySelectorAll("[data-mascot-preview]").forEach((preview) => {
            preview.dataset.gender = gender;
            preview.querySelectorAll("[data-mascot-figure]").forEach((figure) => {
                figure.hidden = figure.dataset.mascotFigure !== gender;
            });
            const image = preview.querySelector("svg[role='img']");
            if (image) {
                image.setAttribute(
                    "aria-label",
                    `${gender === "girl" ? "Girl" : "Boy"} learning mascot`
                );
            }
        });
    };

    document.addEventListener("click", (event) => {
        const button = event.target instanceof Element
            ? event.target.closest("[data-gender-choice], [data-mascot-choice]")
            : null;
        if (!button) return;
        const gender = button.dataset.genderChoice || button.dataset.mascotChoice;
        updateGenderControls(normalizeGender(gender));
    });

    const savedPreference = document.querySelector(
        "[data-gender-toggle] input[name='gender']"
    );
    const initialPreview = document.querySelector("[data-mascot-preview]");
    updateGenderControls(normalizeGender(
        savedPreference ? savedPreference.value
            : initialPreview ? initialPreview.dataset.gender : "boy"
    ));
})();
