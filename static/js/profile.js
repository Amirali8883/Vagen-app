(() => {
    const portal = document.querySelector("[data-profile-portal]");
    if (!portal) return;

    const form = document.getElementById("profile-edit");
    const options = JSON.parse(document.getElementById("profile-options").textContent);
    const getField = (name) => form.elements.namedItem(name);
    const gender = getField("gender");
    const customGender = getField("custom_gender");
    const interestSearch = portal.querySelector("[data-interest-search]");
    const interestGroups = [...portal.querySelectorAll("[data-interest-group]")];
    const interestChecks = [...form.querySelectorAll('input[name="interest_slugs"]')];
    const attractionChecks = [...form.querySelectorAll('input[name="attraction_preferences"]')];
    const intentChecks = [...form.querySelectorAll('input[name="connection_intents"]')];
    const photoSlots = [...portal.querySelectorAll("[data-photo-slot]")].map((element) => {
        const thumbnail = element.querySelector("[data-photo-thumbnail]");
        return {
            element, savedUrl: thumbnail?.getAttribute("src"),
            imageArea: element.querySelector("[data-photo-image-area]"),
            input: element.querySelector("[data-photo-file]"),
            empty: element.querySelector("[data-photo-empty]"),
            caption: element.querySelector("[data-photo-caption]"),
            remove: element.querySelector("[data-photo-remove]"),
            removeLabel: element.querySelector("[data-photo-removal]"),
            uploadText: element.querySelector("[data-photo-upload-label]"),
            order: element.querySelector("[data-photo-order]"),
            moves: element.querySelector("[data-photo-moves]"),
            title: element.querySelector("[data-photo-title]"),
        };
    });
    const card = portal.querySelector("[data-profile-card]");
    const cardPlaceholder = card.querySelector("[data-card-placeholder]");
    const gallery = card.querySelector("[data-card-gallery]");
    const galleryPhotos = gallery.querySelector("[data-card-gallery-photos]");
    const galleryCount = gallery.querySelector("[data-card-gallery-count]");
    const draftLabel = portal.querySelector("[data-preview-draft]");
    const saveStatus = portal.querySelector("[data-save-status]");
    const saveButton = portal.querySelector("[data-submit-profile]");
    const discard = portal.querySelector("[data-discard-profile]");
    const feedback = portal.querySelector("[data-profile-feedback]");
    const fileUrls = new Map();
    let dirty = false;
    let saving = false;
    let accountBusy = false;
    let renderedGallery = "";
    const previewMode = saveButton.disabled;

    function setTab(tab, updateUrl = false) {
        if (!["edit", "preview", "account"].includes(tab)) tab = "edit";
        portal.dataset.view = tab;
        for (const link of portal.querySelectorAll("[data-portal-tab]")) {
            if (link.dataset.portalTab === tab) {
                link.setAttribute("aria-current", "page");
                if (updateUrl && new URL(link.href).search !== location.search) {
                    history.pushState(null, "", link.href);
                    portal.querySelector(".portal-nav").scrollIntoView({ block: "nearest" });
                }
            } else {
                link.removeAttribute("aria-current");
            }
        }
    }

    function setDirty(value) {
        dirty = value;
        portal.toggleAttribute("data-dirty", dirty);
        draftLabel.hidden = !dirty;
        discard.hidden = !dirty;
        discard.disabled = saving;
        saveButton.disabled = previewMode || saving || !dirty;
        saveStatus.textContent = dirty ? "Ulagrede endringer" : "";
    }

    function syncGender(clear = false) {
        const visible = gender.value === "custom";
        customGender.closest("[data-custom-gender]").hidden = !visible;
        customGender.disabled = !visible;
        customGender.required = visible;
        if (clear && !visible) customGender.value = "";
    }

    function syncInterests() {
        const query = interestSearch.value.trim().toLocaleLowerCase("nb");
        let anyMatch = false;
        for (const group of interestGroups) {
            let groupMatch = false;
            for (const option of group.querySelectorAll("[data-interest-option]")) {
                const matches = option.textContent.trim().toLocaleLowerCase("nb").includes(query);
                option.hidden = !matches;
                groupMatch ||= matches;
            }
            group.hidden = !groupMatch;
            anyMatch ||= groupMatch;
        }
        portal.querySelector("[data-no-interests]").hidden = anyMatch;
        const selectedCount = interestChecks.filter((input) => input.checked).length;
        portal.querySelector("[data-interest-count]").textContent = `${selectedCount} av ${options.maxInterests} valgt`;
    }

    function photoSource(slot) {
        const file = slot.input.files[0];
        const previous = fileUrls.get(slot.input);
        if (previous && previous.file !== file) {
            URL.revokeObjectURL(previous.url);
            fileUrls.delete(slot.input);
        }
        if (file && !fileUrls.has(slot.input)) {
            fileUrls.set(slot.input, { file, url: URL.createObjectURL(file) });
        }
        return fileUrls.get(slot.input)?.url || slot.savedUrl || "";
    }

    function setImage(image, src, alt) {
        if (image.getAttribute("src") !== src) image.src = src;
        image.alt = alt;
    }

    function setOptionalImage(container, attribute, src, alt) {
        let image = container.querySelector(`[${attribute}]`);
        if (!src) {
            image?.remove();
            return;
        }
        if (!image) {
            image = document.createElement("img");
            image.setAttribute(attribute, "");
            container.prepend(image);
        }
        setImage(image, src, alt);
    }

    function numberedGallerySlots() {
        return photoSlots.filter((slot) => slot.order).sort((a, b) => Number(a.order.value) - Number(b.order.value));
    }

    function syncPhotoGrid() {
        const occupied = numberedGallerySlots().filter((slot) => photoSource(slot) && !slot.remove.checked);
        for (const slot of photoSlots) {
            const src = photoSource(slot);
            const visible = slot.remove.checked ? "" : src;
            setOptionalImage(slot.imageArea, "data-photo-thumbnail", visible, "");
            slot.empty.hidden = Boolean(visible);
            slot.empty.textContent = slot.remove.checked ? "Merket for fjerning" : "Uten bilde";
            slot.removeLabel.hidden = !src;
            slot.caption.closest("label").hidden = !src || slot.remove.checked;
            slot.uploadText.textContent = src && !slot.remove.checked ? "Bytt bilde" : "Velg bilde";
            if (slot.order) {
                slot.title.textContent = `Galleri ${slot.order.value}`;
                slot.input.setAttribute("aria-label", `Velg galleribilde ${slot.order.value}`);
                const index = occupied.indexOf(slot);
                slot.moves.hidden = index === -1 || occupied.length < 2;
                for (const button of slot.moves.querySelectorAll("button")) {
                    const target = index + Number(button.dataset.photoMove);
                    button.disabled = target < 0 || target >= occupied.length;
                    button.setAttribute("aria-label", `Flytt galleribilde ${slot.order.value} ${target < index ? "frem" : "bak"}`);
                }
            }
        }
    }

    function orderPhotoGrid() {
        const grid = portal.querySelector("[data-photo-grid]");
        for (const slot of numberedGallerySlots()) grid.append(slot.element);
    }

    function renderGallery(name) {
        const photos = numberedGallerySlots().flatMap((slot) => {
            const src = slot.remove.checked ? "" : photoSource(slot);
            return src ? [{ src, caption: slot.caption.value.trim() }] : [];
        });
        const urls = JSON.stringify(photos.map((photo) => photo.src));
        if (renderedGallery !== urls) {
            renderedGallery = urls;
            galleryPhotos.replaceChildren(...photos.map(() => {
                const figure = document.createElement("figure");
                const image = document.createElement("img");
                image.loading = "lazy";
                image.draggable = false;
                figure.append(image, document.createElement("figcaption"));
                return figure;
            }));
        }
        photos.forEach((photo, index) => {
            const [image, caption] = galleryPhotos.children[index].children;
            setImage(image, photo.src, `Bilde ${index + 1} av ${name}`);
            caption.textContent = photo.caption;
            caption.hidden = !photo.caption;
        });
        galleryCount.textContent = `(${photos.length})`;
        gallery.hidden = !photos.length;
    }

    function renderList(selector, items) {
        const list = card.querySelector(selector);
        list.replaceChildren(...items.map((text) => {
            const item = document.createElement("li");
            item.textContent = text;
            return item;
        }));
        list.hidden = !items.length;
    }

    function renderCard() {
        const name = getField("name").value.trim();
        const age = getField("age").value;
        const education = [getField("linje").value, getField("education_year").value.trim()].filter(Boolean).join(" · ");
        const chosenGender = gender.value === "custom" ? customGender.value.trim() : options.gender[gender.value];
        const meta = [age && `${age} år`, education, getField("show_gender").checked && chosenGender].filter(Boolean).join(" · ");
        const bio = getField("bio").value.trim();
        const primary = photoSlots[0];
        const url = primary.remove.checked ? "" : photoSource(primary);
        const caption = card.querySelector("[data-card-primary-caption]");
        const metaElement = card.querySelector("[data-card-meta]");
        const bioElement = card.querySelector("[data-card-bio]");
        card.querySelector("[data-card-name]").textContent = name || "Ditt navn";
        metaElement.textContent = meta;
        metaElement.hidden = !meta;
        bioElement.textContent = bio;
        bioElement.hidden = !bio;
        setOptionalImage(cardPlaceholder.parentElement, "data-card-primary", url, `Profilbilde av ${name || "deg"}`);
        cardPlaceholder.hidden = Boolean(url);
        cardPlaceholder.textContent = Array.from(name)[0]?.toLocaleUpperCase("nb") || "–";
        caption.textContent = url ? primary.caption.value.trim() : "";
        caption.hidden = !caption.textContent;
        renderGallery(name || "deg");
        renderList("[data-card-intents]", intentChecks.filter((input) => input.checked).map((input) => options.intent[input.value]));
        renderList("[data-card-interests]", interestChecks.filter((input) => input.checked)
            .map((input) => input.nextElementSibling.textContent.trim()));
    }

    function markErrors(scope, errors, attribute, summary, fallback = "") {
        for (const target of scope.querySelectorAll(`[${attribute}]`)) {
            const key = target.getAttribute(attribute);
            const message = errors[key] || "";
            target.textContent = message;
            target.hidden = !message;
            for (const input of scope.elements) {
                if (input.name !== key) continue;
                if (message) input.setAttribute("aria-invalid", "true");
                else input.removeAttribute("aria-invalid");
            }
        }
        const message = errors.form || fallback;
        summary.textContent = message;
        summary.hidden = !message;
    }

    async function submitJson(target) {
        const response = await fetch(target.action, {
            method: "POST", body: new FormData(target), headers: { Accept: "application/json" },
        });
        if (!response.headers.get("Content-Type")?.includes("application/json")) {
            throw new Error("Kunne ikke fullføre endringen. Prøv igjen.");
        }
        return { response, body: await response.json() };
    }

    portal.classList.add("portal-enhanced");
    portal.querySelector("[data-interest-search-box]").hidden = false;
    syncGender();
    syncInterests();
    orderPhotoGrid();
    syncPhotoGrid();
    renderCard();
    setDirty(!feedback.hidden);

    portal.addEventListener("click", (event) => {
        const tabLink = event.target.closest("[data-portal-tab]");
        if (!tabLink || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
        event.preventDefault();
        setTab(tabLink.dataset.portalTab, true);
    });
    window.addEventListener("popstate", () => setTab(new URLSearchParams(location.search).get("tab")));
    window.addEventListener("beforeunload", (event) => {
        if (!dirty || previewMode) return;
        event.preventDefault();
        event.returnValue = true;
    });
    window.addEventListener("pagehide", (event) => {
        if (!event.persisted) {
            for (const { url } of fileUrls.values()) URL.revokeObjectURL(url);
        }
    });

    interestSearch.addEventListener("input", syncInterests);
    form.addEventListener("change", (event) => {
        const input = event.target;
        if (input === interestSearch) return;
        if (input === gender) syncGender(true);
        if (attractionChecks.includes(input) && input.checked) {
            for (const other of attractionChecks) {
                if (other !== input && (input.value === "everyone" || other.value === "everyone")) other.checked = false;
            }
        }
        if (interestChecks.includes(input)) {
            if (interestChecks.filter((checkbox) => checkbox.checked).length > options.maxInterests) {
                input.checked = false;
                const target = form.querySelector('[data-field-error="interest_slugs"]');
                target.textContent = `Du kan velge opptil ${options.maxInterests} interesser.`;
                target.hidden = false;
            } else {
                form.querySelector('[data-field-error="interest_slugs"]').hidden = true;
            }
            syncInterests();
        }
        const slot = photoSlots.find((photo) => photo.input === input);
        if (slot && input.files.length) slot.remove.checked = false;
        syncPhotoGrid();
        setDirty(true);
        renderCard();
    });
    form.addEventListener("input", (event) => {
        if (event.target === interestSearch || !["text", "number", "textarea"].includes(event.target.type)) return;
        setDirty(true);
        renderCard();
    });
    form.addEventListener("invalid", (event) => {
        if (event.target !== interestSearch && portal.dataset.view !== "edit") setTab("edit", true);
    }, true);
    form.addEventListener("click", (event) => {
        const button = event.target.closest("[data-photo-move]");
        if (!button) return;
        const occupied = numberedGallerySlots().filter((slot) => photoSource(slot) && !slot.remove.checked);
        const slot = occupied.find((photo) => photo.moves.contains(button));
        const target = occupied[occupied.indexOf(slot) + Number(button.dataset.photoMove)];
        if (!slot || !target) return;
        [slot.order.value, target.order.value] = [target.order.value, slot.order.value];
        orderPhotoGrid();
        syncPhotoGrid();
        (button.disabled ? slot.moves.querySelector("button:not(:disabled)") : button)?.focus();
        renderCard();
        setDirty(true);
    });

    discard.addEventListener("click", () => {
        form.reset();
        syncGender();
        syncInterests();
        orderPhotoGrid();
        syncPhotoGrid();
        renderCard();
        markErrors(form, {}, "data-field-error", feedback);
        setDirty(false);
        portal.querySelector('[data-portal-tab="edit"]').focus();
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (saving || previewMode) return;
        saving = true;
        setDirty(dirty);
        saveStatus.textContent = "Lagrer …";
        try {
            const submission = submitJson(form);
            form.inert = true;
            const { response, body } = await submission;
            form.inert = false;
            if (response.ok) {
                setDirty(false);
                location.assign(body.redirect_url);
                return;
            }
            setTab("edit", true);
            markErrors(form, body.errors || {}, "data-field-error", feedback,
                body.error || "Kontroller feltene som er markert, og prøv igjen.");
            feedback.focus();
        } catch (error) {
            form.inert = false;
            setTab("edit", true);
            markErrors(form, {}, "data-field-error", feedback, error.message || "Kunne ikke lagre profilen.");
            feedback.focus();
        } finally {
            saving = false;
            setDirty(dirty);
        }
    });

    const usernameForm = portal.querySelector('[data-account-form="username"]');
    const usernameInput = usernameForm.elements.namedItem("username");
    const availability = document.getElementById("username-availability");
    let availabilityTimer;
    let availabilityRequest;

    function cancelAvailability() {
        clearTimeout(availabilityTimer);
        availabilityRequest?.abort();
    }

    usernameInput.addEventListener("input", () => {
        cancelAvailability();
        const value = usernameInput.value.trim().toLowerCase();
        availability.textContent = "";
        availability.removeAttribute("data-error");
        if (value.length < 3 || previewMode) return;
        availability.textContent = "Sjekker brukernavn …";
        availabilityTimer = setTimeout(async () => {
            const controller = new AbortController();
            availabilityRequest = controller;
            try {
                const url = new URL(usernameForm.dataset.availabilityUrl, location.origin);
                url.searchParams.set("username", value);
                const response = await fetch(url, { signal: controller.signal });
                const body = await response.json();
                if (controller.signal.aborted) return;
                availability.textContent = body.error || {
                    available: "Brukernavnet er ledig.", taken: "Brukernavnet er i bruk.",
                    current: "Dette er brukernavnet ditt.", invalid: "Velg et gyldig brukernavn.",
                }[body.status];
                availability.toggleAttribute("data-error", !response.ok || ["taken", "invalid"].includes(body.status));
            } catch {
                if (!controller.signal.aborted) availability.textContent = "Kunne ikke sjekke brukernavnet nå.";
            }
        }, 350);
    });

    for (const accountForm of portal.querySelectorAll("[data-account-form]")) {
        accountForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (accountBusy || previewMode) return;
            accountBusy = true;
            const button = accountForm.querySelector('[type="submit"]');
            const summary = accountForm.querySelector("[data-account-feedback]");
            const section = accountForm.dataset.accountForm;
            button.disabled = true;
            if (section === "username") {
                cancelAvailability();
                availability.textContent = "";
            }
            try {
                const { response, body } = await submitJson(accountForm);
                summary.toggleAttribute("data-error", !response.ok);
                markErrors(accountForm, body.errors || {}, "data-account-field-error", summary,
                    body.message || body.error || "Kontroller feltene som er markert.");
                if (!response.ok) {
                    accountForm.querySelector('[aria-invalid="true"]')?.focus();
                    return;
                }
                for (const input of accountForm.querySelectorAll('input[type="password"]')) input.value = "";
                if (body.csrf_token) {
                    for (const token of document.querySelectorAll('input[name="csrf_token"]')) token.value = body.csrf_token;
                }
                if (section === "username") {
                    usernameInput.value = body.username;
                    portal.querySelector("[data-current-username]").textContent = body.username;
                    portal.querySelector("[data-password-username]").value = body.username;
                }
                if (section === "discovery") {
                    accountForm.elements.namedItem("paused").value = body.paused ? "0" : "1";
                    accountForm.querySelector("[data-discovery-state]").textContent = body.message;
                    portal.querySelector("[data-preview-paused]").hidden = !body.paused;
                    button.setAttribute("aria-checked", String(body.paused));
                    summary.hidden = true;
                }
            } catch (error) {
                summary.toggleAttribute("data-error", true);
                markErrors(accountForm, {}, "data-account-field-error", summary, error.message || "Kunne ikke lagre endringen.");
            } finally {
                button.disabled = false;
                accountBusy = false;
            }
        });
    }
})();
