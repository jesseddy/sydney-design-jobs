// Tuning panel for the page's design values, using DialKit (https://www.dialkit.dev, MIT).
// Only loaded when the page is opened with ?tune at the end of the address, e.g.
//   site/index.html?tune
// Each control changes one of the CSS variables at the top of index.html. Tweaks are remembered
// in this browser between reloads. When you're happy, press "Copy CSS values" and paste the
// result over the design values block it names (the html.style-frame block near the end of the
// styles, or its dark-theme twin).
(function () {
  if (!window.DialKit) {
    console.warn("DialKit didn't load (offline?), so the tuning panel is unavailable.");
    return;
  }

  const root = document.documentElement;
  const css = getComputedStyle(root);
  const FONTS = ["Switzer", "Inter", "Satoshi", "General Sans", "Allo"];  // loaded in index.html
  const num = name => parseFloat(css.getPropertyValue(name));
  const str = name => css.getPropertyValue(name).trim();
  // The page has no cards, so there are no controls for card corners or the gap between cards.
  // Colours are tuned per theme: the colour controls edit whichever theme is showing (switch with
  // the light/dark button in the top bar; the page reloads so the panel picks up that theme).
  // Sizes, spacing and weights are shared by both themes.
  const theme = root.dataset.theme === "dark" ? "dark" : "light";
  const COLOUR_PATHS = new Set([
    "Colour.lineColour", "Cards.rowHover", "Chips.countColour",
    "Card headers.background", "Card headers.titleColour", "Card headers.noteColour",
    "Caution badge.background", "Caution badge.textColour", "Caution badge.flagColour", "Caution badge.borderColour",
  ]);
  // Colour defaults as #rrggbb(aa), whatever form the CSS uses (e.g. color-mix), for the pickers.
  const hex = value => {
    const ctx = document.createElement("canvas").getContext("2d");
    ctx.fillStyle = "#000"; ctx.fillStyle = value; ctx.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
    const h = n => n.toString(16).padStart(2, "0");
    return `#${h(r)}${h(g)}${h(b)}${a < 255 ? h(a) : ""}`;
  };
  const colour = name => hex(str(name));
  // Tuned colours go in a style element scoped to the current theme, so the other theme keeps its own.
  const themeStyle = document.createElement("style");
  themeStyle.id = "tune-theme-colours";
  document.head.append(themeStyle);
  // Switching theme while tuning reloads the page, so the colour controls show that theme's values.
  if (window.toggleTheme) {
    const toggle = window.toggleTheme;
    window.toggleTheme = () => { toggle(); location.reload(); };
  }

  // Each entry: CSS variable, unit, and the control. Defaults come from the CSS, so the panel
  // always starts from whatever is in index.html.
  const VARS = {
    "Colour.brand":          { css: "--brand",           unit: "" },
    "Colour.darkModeTint":   { css: "--brand-dark-tint", unit: "" },
    "Colour.lineColour":     { css: "--line-color",      unit: "" },
    "Text.fontScale":        { css: "--font-scale",      unit: "" },
    "Text.introSize":        { css: "--intro-size",      unit: "rem" },
    "Font.roundness":  { css: "--font-rond",       unit: "" },
    "Font.bodyWeight": { css: "--body-weight",     unit: "" },
    "Font.pageTitleWeight":      { css: "--page-title-weight",    unit: "" },
    "Font.sectionHeadingWeight": { css: "--section-title-weight", unit: "" },
    "Font.roleTitleWeight":      { css: "--role-title-weight",    unit: "" },
    "Font.companyNameWeight":    { css: "--company-name-weight",  unit: "" },
    "Font.otherCompanyWeight":   { css: "--other-company-weight", unit: "" },
    "Font.companyNameSize":      { css: "--company-name-size",    unit: "rem" },
    "Font.chipWeight":           { css: "--chip-weight",          unit: "" },
    "Font.chipCountWeight":      { css: "--chip-count-weight",    unit: "" },
    "Font.tagWeight":            { css: "--tag-weight",           unit: "" },
    // Optical size is handled separately (auto switch + slider), see opticalSize() below.
    "Cards.cornerRadius":    { css: "--card-radius",     unit: "px" },
    "Cards.tagAndSearchRadius": { css: "--control-radius", unit: "px" },
    "Cards.gapBetween":      { css: "--card-gap",        unit: "rem" },
    "Cards.rowPadding":      { css: "--row-pad-y",       unit: "rem" },
    "Companies.boxPaddingY":       { css: "--companies-box-pad-y", unit: "rem" },
    "Companies.rowPaddingY":       { css: "--company-row-pad-y",   unit: "rem" },
    "Companies.otherRowPaddingY":  { css: "--other-row-pad-y",     unit: "rem" },
    "Chips.paddingY":        { css: "--chip-pad-y",      unit: "rem" },
    "Chips.paddingX":        { css: "--chip-pad-x",      unit: "rem" },
    "Chips.cornerRadius":    { css: "--chip-radius",     unit: "px" },
    "Chips.fontSize":        { css: "--chip-font",       unit: "rem" },
    "Chips.countColour":     { css: "--chip-count-color", unit: "" },
    "Card headers.background":  { css: "--group-header-bg",    unit: "" },
    "Cards.rowHover":           { css: "--row-hover-bg",       unit: "" },
    "Card headers.titleSize":   { css: "--group-title-size",   unit: "rem" },
    "Card headers.titleWeight": { css: "--group-title-weight", unit: "" },
    "Card headers.titleColour": { css: "--group-title-color",  unit: "" },
    "Card headers.noteSize":    { css: "--group-note-size",    unit: "rem" },
    "Card headers.noteWeight":  { css: "--group-note-weight",  unit: "" },
    "Card headers.noteColour":  { css: "--group-note-color",   unit: "" },
    "Caution badge.background": { css: "--caution-badge-bg",    unit: "" },
    "Caution badge.textColour": { css: "--caution-badge-text",  unit: "" },
    "Caution badge.flagColour": { css: "--caution-badge-icon",  unit: "" },
    "Caution badge.fontSize":   { css: "--caution-badge-size",  unit: "rem" },
    "Caution badge.paddingY":   { css: "--caution-badge-pad-y", unit: "rem" },
    "Caution badge.paddingX":   { css: "--caution-badge-pad-x", unit: "rem" },
    "Caution badge.cornerRadius": { css: "--caution-badge-radius", unit: "px" },
    "Caution badge.borderWidth": { css: "--caution-badge-border-width", unit: "px" },
    "Caution badge.borderColour": { css: "--caution-badge-border-color", unit: "" },
    "Caution badge.fontWeight": { css: "--caution-badge-weight", unit: "" },
  };

  DialKit.createDialRoot({ position: "bottom-right", defaultOpen: true, theme: "system" });

  const kit = DialKit.createDialKit(
    theme === "dark" ? "Page style · dark theme" : "Page style · light theme",
    {
      Colour: {
        brand: { type: "color", default: str("--brand") },
        darkModeTint: { type: "color", default: str("--brand-dark-tint") },
        lineColour: { type: "color", default: colour("--line-color") },  // this theme
      },
      Text: {
        fontScale: [num("--font-scale"), 0.75, 1.1, 0.01],
        // The intro sentence and "Last checked" line under the page title.
        introSize: [num("--intro-size"), 0.7, 1.4, 0.025],
      },
      // Allo's variable axes. Roundness: 0 sharp, 100 fully rounded (default 50).
      // Optical size: automatic follows each text size; switch it off to set one value for
      // all text (9 = sturdy small-text shapes, 32 = refined display shapes).
      "Font": {
        family: { type: "select", options: FONTS, default: FONTS.find(f => str("--page-font").includes(f)) || FONTS[0] },
        roundness: [num("--font-rond"), 0, 100, 1],
        autoOpticalSize: str("--font-opsz") === "auto",
        opticalSize: [str("--font-opsz") === "auto" ? 14 : num("--font-opsz"), 9, 32, 1],
        bodyWeight: [num("--body-weight"), 300, 600, 10],
        // Text with its own weight (Body Weight doesn't reach these). Card header title and
        // note weights are in "Card headers".
        pageTitleWeight: [num("--page-title-weight"), 300, 900, 10],
        sectionHeadingWeight: [num("--section-title-weight"), 300, 900, 10],
        roleTitleWeight: [num("--role-title-weight"), 300, 900, 10],
        companyNameWeight: [num("--company-name-weight"), 300, 900, 10],
        otherCompanyWeight: [num("--other-company-weight"), 300, 900, 10],
        companyNameSize: [num("--company-name-size"), 0.7, 1.2, 0.025],
        chipWeight: [num("--chip-weight"), 300, 900, 10],
        chipCountWeight: [num("--chip-count-weight"), 300, 900, 10],
        tagWeight: [num("--tag-weight"), 300, 900, 10],
      },
      Cards: {
        tagAndSearchRadius: [num("--control-radius"), 0, 24, 1],
        rowPadding: [num("--row-pad-y"), 0.25, 1.5, 0.025],
        rowHover: { type: "color", default: colour("--row-hover-bg") },  // this theme
      },
      // The companies column. Box padding Y: space above and below each heading (in the card
      // look, inside the top and bottom of each box). Row padding: "Companies hiring now";
      // other row padding: "Other companies we track".
      Companies: {
        boxPaddingY: [num("--companies-box-pad-y"), 0, 3, 0.05],
        rowPaddingY: [num("--company-row-pad-y"), 0.1, 1.5, 0.025],
        otherRowPaddingY: [num("--other-row-pad-y"), 0.1, 1.5, 0.025],
      },
      Chips: {
        paddingY: [num("--chip-pad-y"), 0.1, 1, 0.025],
        paddingX: [num("--chip-pad-x"), 0.25, 2, 0.025],
        cornerRadius: [num("--chip-radius"), 0, 24, 1],
        fontSize: [num("--chip-font"), 0.7, 1.1, 0.025],
        countColour: { type: "color", default: colour("--chip-count-color") },  // this theme
      },
      // "Posted this week" (title) and "0–7 days · 2" (note). Colours: light mode only.
      "Card headers": {
        background: { type: "color", default: colour("--group-header-bg") },
        titleSize: [num("--group-title-size"), 0.75, 1.5, 0.025],
        titleWeight: [num("--group-title-weight"), 300, 900, 100],
        titleColour: { type: "color", default: colour("--group-title-color") },
        noteSize: [num("--group-note-size"), 0.65, 1.25, 0.025],
        noteWeight: [num("--group-note-weight"), 300, 900, 100],
        noteColour: { type: "color", default: colour("--group-note-color") },
      },
      // "Proceed with caution" badge beside a role's date. Colours: light mode.
      "Caution badge": {
        background: { type: "color", default: colour("--caution-badge-bg") },
        textColour: { type: "color", default: colour("--caution-badge-text") },
        flagColour: { type: "color", default: colour("--caution-badge-icon") },
        fontSize: [num("--caution-badge-size"), 0.6, 1, 0.025],
        paddingY: [num("--caution-badge-pad-y"), 0, 0.5, 0.025],
        paddingX: [num("--caution-badge-pad-x"), 0, 1.25, 0.025],
        cornerRadius: [num("--caution-badge-radius"), 0, 24, 1],
        borderWidth: [num("--caution-badge-border-width"), 0, 3, 1],
        borderColour: { type: "color", default: colour("--caution-badge-border-color") },
        fontWeight: [num("--caution-badge-weight"), 300, 900, 10],
      },
      copyCss: { type: "action", label: "Copy CSS values" },
      reset: { type: "action", label: "Reset to page defaults" },
    },
    {
      // Saved tweaks are tied to the current CSS defaults. When the defaults in index.html
      // change, this id changes too, so the panel starts fresh instead of re-applying
      // tweaks made against the old defaults.
      id: `sydney-design-jobs-style-${defaultsHash()}-${theme}`,
      persist: true,
      onAction: action => (String(action).includes("reset") ? kit.resetValues() : copyCss()),
    }
  );
  forgetOldTweaks();

  // A short fingerprint of the current CSS defaults.
  function defaultsHash() {
    // Only the shared (non-colour) values, so both themes' saved tweaks share one fingerprint.
    const shared = Object.entries(VARS).filter(([path]) => !COLOUR_PATHS.has(path)).map(([, v]) => str(v.css));
    const text = shared.join("|") + "|" + str("--font-opsz") + "|" + str("--page-font");
    let h = 5381;
    for (let i = 0; i < text.length; i++) h = ((h << 5) + h + text.charCodeAt(i)) >>> 0;
    return h.toString(36);
  }

  // Remove tweaks saved against older defaults (DialKit stores them under "dialkit:<id>...").
  function forgetOldTweaks() {
    try {
      const current = `sydney-design-jobs-style-${defaultsHash()}`;  // both themes start with this
      for (const key of Object.keys(localStorage)) {
        const ours = key.startsWith("dialkit:sydney-design-jobs-style") || key.startsWith("dialkit:Page style");
        if (ours && !key.includes(current)) localStorage.removeItem(key);
      }
    } catch (e) {
      // Storage can be blocked (private windows); nothing to clean up then.
    }
  }

  const get = (values, path) => path.split(".").reduce((o, k) => o && o[k], values);
  const format = (v, unit) => (typeof v === "number" ? +v.toFixed(3) + unit : v);

  // "auto", or the fixed optical size when the auto switch is off.
  const pageFont = values => `"${(values["Font"] || {}).family || FONTS[0]}"`;
  const opticalSize = values => {
    const font = values["Font"] || {};
    return font.autoOpticalSize === false ? String(Math.round(font.opticalSize)) : "auto";
  };

  function apply(values) {
    const themed = [];
    for (const [path, { css: name, unit }] of Object.entries(VARS)) {
      const v = get(values, path);
      if (v == null) continue;
      if (COLOUR_PATHS.has(path)) themed.push(`${name}: ${format(v, unit)};`);
      else root.style.setProperty(name, format(v, unit));
    }
    // :root:root beats the page's own theme rules (html.style-frame[data-theme=dark]).
    themeStyle.textContent = `:root:root[data-theme=${theme}] { ${themed.join(" ")} }`;
    root.style.setProperty("--font-opsz", opticalSize(values));
    root.style.setProperty("--page-font", pageFont(values));
    window.applyOpticalSize?.();
  }

  function copyCss() {
    const values = kit.getValues();
    // Light theme: every value (sizes, spacing, weights and the light colours).
    // Dark theme: just the dark colours, for the dark design values block.
    const dark = theme === "dark";
    const lines = Object.entries(VARS)
      .filter(([path]) => get(values, path) != null && (!dark || COLOUR_PATHS.has(path)))
      .map(([path, { css: name, unit }]) => `  ${name}: ${format(get(values, path), unit)};`);
    if (!dark) {
      lines.push(`  --page-font: ${pageFont(values)};`);
      lines.push(`  --font-opsz: ${opticalSize(values)};`);
    }
    const text = `html.style-frame${dark ? "[data-theme=dark]" : ""} {\n${lines.join("\n")}\n}`;
    const where = dark
      ? "the dark design values block (html.style-frame[data-theme=dark], near the end of the styles). This copies the dark colours only; copy in the light theme for everything else"
      : "the design values block (html.style-frame, near the end of the styles)";
    console.log(text);
    navigator.clipboard?.writeText(text).then(
      () => alert(`Copied. Paste it over ${where}.`),
      () => prompt("Copy these values:", text)
    ) ?? prompt("Copy these values:", text);
  }

  kit.subscribe(apply);
})();
