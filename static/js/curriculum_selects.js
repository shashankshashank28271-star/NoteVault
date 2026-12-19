// Linked branch, semester, subject, and module selectors.
// Changes here can affect academic filters on upload, notes, requests, and syllabus pages.

// CONTROLS: Handles the DOMContentLoaded event for academic selection forms.
document.addEventListener("DOMContentLoaded", () => {
    // CONTROLS: Keeps track of the catalog element.
    const catalogElement = document.querySelector("[data-curriculum-subject-catalog]");
    if (!catalogElement) return;

    // CONTROLS: Keeps track of the catalog.
    const catalog = JSON.parse(catalogElement.textContent);
    // CONTROLS: Handles this browser interaction for academic selection forms.
    document.querySelectorAll("[data-curriculum-subject-selects]").forEach((form) => {
        // CONTROLS: Keeps track of the branch select.
        const branchSelect = form.querySelector("[data-curriculum-branch]");
        // CONTROLS: Keeps track of the semester select.
        const semesterSelect = form.querySelector("[data-curriculum-semester]");
        // CONTROLS: Keeps track of the subject select.
        const subjectSelect = form.querySelector("[data-curriculum-subject]");
        // CONTROLS: Keeps track of the module select.
        const moduleSelect = form.querySelector("[data-curriculum-module]");
        if (!branchSelect || !semesterSelect || !subjectSelect) return;
        // CONTROLS: Keeps track of the strict cascade.
        const strictCascade = form.hasAttribute("data-strict-cascade");

        // CONTROLS: Runs the make placeholder handler for academic selection forms.
        const makePlaceholder = (select, fallback) => {
            // CONTROLS: Keeps track of the placeholder.
            const placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = select.dataset.placeholder || fallback;
            placeholder.disabled = true;
            placeholder.selected = true;
            return placeholder;
        };

        // CONTROLS: Runs the update modules handler for academic selection forms.
        const updateModules = (preferredModule) => {
            if (!moduleSelect) return;
            // CONTROLS: Keeps track of the branch catalog.
            const branchCatalog = catalog[branchSelect.value] || {};
            // CONTROLS: Keeps track of the subjects.
            const subjects = branchCatalog[semesterSelect.value] || [];
            // CONTROLS: Keeps track of the selected subject.
            const selectedSubject = subjects.find(
                // CONTROLS: Handles this browser interaction for academic selection forms.
                (subject) => subject.code === subjectSelect.value
            );
            // CONTROLS: Keeps track of the modules.
            const modules = selectedSubject && Array.isArray(selectedSubject.modules)
                ? selectedSubject.modules
                : [];

            moduleSelect.replaceChildren(
                makePlaceholder(moduleSelect, "Choose a module")
            );
            // CONTROLS: Handles this browser interaction for academic selection forms.
            modules.forEach((module) => {
                // CONTROLS: Keeps track of the option.
                const option = document.createElement("option");
                option.value = `Module ${module.number}`;
                option.textContent = module.title
                    ? `${option.value} - ${module.title}`
                    : option.value;
                moduleSelect.appendChild(option);
            });

            if (selectedSubject) {
                // CONTROLS: Keeps track of the full syllabus.
                const fullSyllabus = document.createElement("option");
                fullSyllabus.value = "Full Syllabus";
                fullSyllabus.textContent = "Full Syllabus";
                moduleSelect.appendChild(fullSyllabus);
            }

            if (strictCascade) {
                moduleSelect.disabled = (
                    !branchSelect.value
                    || !semesterSelect.value
                    || !selectedSubject
                    || modules.length === 0
                );
            }
            if (preferredModule && Array.from(moduleSelect.options).some(
                // CONTROLS: Handles this browser interaction for academic selection forms.
                (option) => option.value === preferredModule
            )) {
                moduleSelect.value = preferredModule;
            }
        };

        // CONTROLS: Runs the update subjects handler for academic selection forms.
        const updateSubjects = (preferredCode, preferredModule) => {
            if (strictCascade) {
                semesterSelect.disabled = !branchSelect.value;
                subjectSelect.disabled = !branchSelect.value || !semesterSelect.value;
                if (subjectSelect.disabled) {
                    subjectSelect.replaceChildren(
                        makePlaceholder(subjectSelect, "Choose a subject")
                    );
                    updateModules(preferredModule);
                    return;
                }
            }

            // CONTROLS: Keeps track of the branches.
            const branches = branchSelect.value && branchSelect.value !== "all"
                ? [branchSelect.value]
                : Object.keys(catalog);
            // CONTROLS: Keeps track of the semesters.
            const semesters = semesterSelect.value
                ? [semesterSelect.value]
                : null;
            // CONTROLS: Keeps track of the subjects.
            const subjects = [];
            // CONTROLS: Keeps track of the seen codes.
            const seenCodes = new Set();

            // CONTROLS: Handles this browser interaction for academic selection forms.
            branches.forEach((branch) => {
                // CONTROLS: Keeps track of the branch catalog.
                const branchCatalog = catalog[branch] || {};
                // CONTROLS: Keeps track of the semester names.
                const semesterNames = semesters || Object.keys(branchCatalog);
                // CONTROLS: Handles this browser interaction for academic selection forms.
                semesterNames.forEach((semester) => {
                    // CONTROLS: Handles this browser interaction for academic selection forms.
                    (branchCatalog[semester] || []).forEach((subject) => {
                        if (!seenCodes.has(subject.code)) {
                            subjects.push(subject);
                            seenCodes.add(subject.code);
                        }
                    });
                });
            });

            subjectSelect.replaceChildren();
            subjectSelect.appendChild(
                makePlaceholder(subjectSelect, "Choose a subject")
            );

            // CONTROLS: Handles this browser interaction for academic selection forms.
            subjects.forEach((subject) => {
                // CONTROLS: Keeps track of the option.
                const option = document.createElement("option");
                option.value = subject.code;
                option.textContent = `${subject.code} - ${subject.name}`;
                subjectSelect.appendChild(option);
            });

            if (strictCascade) {
                subjectSelect.disabled = subjects.length === 0;
            }
            if (preferredCode && seenCodes.has(preferredCode)) {
                subjectSelect.value = preferredCode;
            }
            updateModules(preferredModule);
        };

        updateSubjects(subjectSelect.value, moduleSelect ? moduleSelect.value : "");
        // CONTROLS: Handles the change event for academic selection forms.
        branchSelect.addEventListener("change", () => {
            if (strictCascade) semesterSelect.value = "";
            updateSubjects("");
        });
        // CONTROLS: Handles the change event for academic selection forms.
        semesterSelect.addEventListener("change", () => updateSubjects(""));
        // CONTROLS: Handles the change event for academic selection forms.
        subjectSelect.addEventListener("change", () => updateModules(""));
    });
});
