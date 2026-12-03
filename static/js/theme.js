(() => {
    const root = document.documentElement;
    const storageKey = "vagenmatch-theme";
    const systemTheme = window.matchMedia("(prefers-color-scheme: dark)");

    try {
        const savedTheme = localStorage.getItem(storageKey);
        if (savedTheme === "light" || savedTheme === "dark") {
            root.dataset.theme = savedTheme;
        }
    } catch {
        // The device preference still works when storage is blocked.
    }

    document.addEventListener("DOMContentLoaded", () => {
        const toggle = document.getElementById("themeToggle");
        const icon = toggle.firstElementChild;
        const currentTheme = () => root.dataset.theme || (systemTheme.matches ? "dark" : "light");

        const updateToggle = () => {
            const dark = currentTheme() === "dark";
            toggle.setAttribute("aria-pressed", String(dark));
            toggle.title = dark ? "Bytt til lyst tema" : "Bytt til mørkt tema";
            icon.textContent = dark ? "☀" : "☾";
        };

        toggle.addEventListener("click", () => {
            const nextTheme = currentTheme() === "dark" ? "light" : "dark";
            root.dataset.theme = nextTheme;
            updateToggle();
            try {
                localStorage.setItem(storageKey, nextTheme);
            } catch {
                // The override remains active for this page.
            }
        });

        systemTheme.addEventListener("change", updateToggle);
        updateToggle();
        toggle.hidden = false;
    });
})();
