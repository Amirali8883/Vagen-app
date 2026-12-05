(() => {
    const root = document.documentElement;
    const storageKey = "vagenmatch-theme";

    try {
        const savedTheme = localStorage.getItem(storageKey);
        if (savedTheme === "light" || savedTheme === "dark") {
            root.dataset.theme = savedTheme;
        }
    } catch {
        // The default light theme still works when storage is blocked.
    }

    document.addEventListener("DOMContentLoaded", () => {
        const toggle = document.getElementById("themeToggle");
        const moon = toggle.querySelector('[data-theme-icon="light"]');
        const sun = toggle.querySelector('[data-theme-icon="dark"]');
        const currentTheme = () => root.dataset.theme || "light";
        let transitionFrame = 0;

        const updateToggle = () => {
            const dark = currentTheme() === "dark";
            toggle.setAttribute("aria-checked", String(dark));
            toggle.dataset.tooltip = dark ? "Bytt til lyst tema" : "Bytt til mørkt tema";
            moon.toggleAttribute("hidden", dark);
            sun.toggleAttribute("hidden", !dark);
        };

        toggle.addEventListener("click", () => {
            const nextTheme = currentTheme() === "dark" ? "light" : "dark";
            cancelAnimationFrame(transitionFrame);
            root.classList.add("theme-switching");
            root.dataset.theme = nextTheme;
            updateToggle();
            transitionFrame = requestAnimationFrame(() => {
                transitionFrame = requestAnimationFrame(() => root.classList.remove("theme-switching"));
            });
            try {
                localStorage.setItem(storageKey, nextTheme);
            } catch {
                // The override remains active for this page.
            }
        });

        updateToggle();
        toggle.hidden = false;
    });
})();
