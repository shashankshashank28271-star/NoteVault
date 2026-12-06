document.addEventListener("DOMContentLoaded", () => {
    const catalogElement = document.querySelector("[data-curriculum-subject-catalog]");
    if (!catalogElement) return;

    const catalog = JSON.parse(catalogElement.textContent);
    document.querySelectorAll("[data-curriculum-subject-selects]").forEach((form) => {
        const branchSelect = form.querySelector("[data-curriculum-branch]");
        const semesterSelect = form.querySelector("[data-curriculum-semester]");
        const subjectSelect = form.querySelector("[data-curriculum-subject]");
        if (!branchSelect || !semesterSelect || !subjectSelect) return;
        const strictCascade = form.hasAttribute("data-strict-cascade");

        const makePlaceholder = () => {
            const placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = subjectSelect.dataset.placeholder || "Choose a subject";
            placeholder.disabled = true;
            placeholder.selected = true;
            return placeholder;
        };

        const updateSubjects = (preferredCode) => {
            if (strictCascade) {
                semesterSelect.disabled = !branchSelect.value;
                subjectSelect.disabled = !branchSelect.value || !semesterSelect.value;
                if (subjectSelect.disabled) {
                    subjectSelect.replaceChildren(makePlaceholder());
                    return;
                }
            }

            const branches = branchSelect.value
                ? [branchSelect.value]
                : Object.keys(catalog);
            const semesters = semesterSelect.value
                ? [semesterSelect.value]
                : null;
            const subjects = [];
            const seenCodes = new Set();

            branches.forEach((branch) => {
                const branchCatalog = catalog[branch] || {};
                const semesterNames = semesters || Object.keys(branchCatalog);
                semesterNames.forEach((semester) => {
                    (branchCatalog[semester] || []).forEach((subject) => {
                        if (!seenCodes.has(subject.code)) {
                            subjects.push(subject);
                            seenCodes.add(subject.code);
                        }
                    });
                });
            });

            subjectSelect.replaceChildren();
            subjectSelect.appendChild(makePlaceholder());

            subjects.forEach((subject) => {
                const option = document.createElement("option");
                option.value = subject.code;
                option.textContent = `${subject.code} - ${subject.name}`;
                subjectSelect.appendChild(option);
            });

            if (preferredCode && seenCodes.has(preferredCode)) {
                subjectSelect.value = preferredCode;
            }
        };

        updateSubjects(subjectSelect.value);
        branchSelect.addEventListener("change", () => {
            if (strictCascade) semesterSelect.value = "";
            updateSubjects("");
        });
        semesterSelect.addEventListener("change", () => updateSubjects(""));
    });
});
