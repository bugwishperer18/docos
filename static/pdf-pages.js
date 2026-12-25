/*
 * Page operations that run without a server: join, split, organize and rotate.
 *
 * A PDF is a graph of objects. Join, Split and Organize copy only what the kept pages need into a new file,
 * so nothing from a page that was left out travels along. Form fields, bookmarks, links and layers are
 * rebuilt for the kept pages. This file knows nothing about the page, so it also runs in a worker and in Node.
 */
(function (root) {
  const {
    PDFArray, PDFBool, PDFDict, PDFDocument, PDFHexString, PDFInvalidObject, PDFName, PDFNull, PDFNumber, PDFRawStream,
    PDFRef, PDFStream, PDFString,
  } = root.PDFLib;

  const name = (value) => PDFName.of(value);
  const isText = (value) => value instanceof PDFString || value instanceof PDFHexString;
  const DAMAGED = "This file could not be read as a valid PDF. Try opening and re-saving it, then use the repaired copy.";
  /** An error whose message is written for the person using the tool. */
  const problem = (message) => Object.assign(new Error(message), { friendly: true });
  const PAGE_KEYS = ["Resources", "MediaBox", "CropBox", "Rotate"];
  // These describe the source document as a whole, or point at pages that may be gone.
  const SKIPPED_PAGE_KEYS = new Set(["Parent", "B", "StructParents", "Tabs", "Annots", ...PAGE_KEYS]);

  // Page numbers

  function pageNumber(text, label) {
    if (!/^\d+$/.test(text)) throw problem(`Invalid ${label}`);
    return Number(text);
  }

  function parseSequence(value, total, label, defaultAll) {
    let text = (value || "").trim().toLowerCase();
    if (text === "all") {
      text = "";
      defaultAll = true;
    }
    if (!text) return defaultAll ? Array.from({ length: total }, (_, index) => index) : [];
    const pages = [];
    text.split(",").map((part) => part.trim()).filter(Boolean).forEach((part) => {
      const dash = part.indexOf("-");
      const start = pageNumber((dash < 0 ? part : part.slice(0, dash)).trim(), `${label}: ${part}`);
      const end = dash < 0 ? start : pageNumber(part.slice(dash + 1).trim(), `${label}: ${part}`);
      if (start < 1 || end < 1 || start > total || end > total) {
        throw problem(`${part} is outside this PDF's ${total} pages.`);
      }
      const step = end >= start ? 1 : -1;
      for (let page = start; page !== end + step; page += step) pages.push(page - 1);
    });
    return pages;
  }

  function parseRanges(value, total) {
    const sections = [];
    (value || "").split(",").map((part) => part.trim()).filter(Boolean).forEach((part) => {
      const pages = parseSequence(part, total, "page range", false);
      if (part.toLowerCase() === "all" || pages[0] > pages[pages.length - 1]) throw problem(`Invalid page range: ${part}`);
      sections.push({ label: part, pages });
    });
    if (!sections.length) throw problem("Enter page ranges such as 1-3, 5, 8-10.");
    return sections;
  }

  // Reading

  async function open(bytes, password) {
    const options = { updateMetadata: false, preserveXFA: true, parseSpeed: 1500 };
    let probe;
    try {
      probe = await PDFDocument.load(bytes, { ...options, ignoreEncryption: true });
    } catch (_error) {
      throw problem(DAMAGED);
    }
    if (!probe.isEncrypted) return probe;
    if (!password) throw problem("This PDF is encrypted. Enter the current password.");
    try {
      return await PDFDocument.load(bytes, { ...options, password });
    } catch (error) {
      if (/password/i.test(error?.message || "")) throw problem("The password did not unlock this PDF.");
      throw problem("DocOS could not unlock this PDF in the browser.");
    }
  }

  const dictOf = (object) => (object instanceof PDFStream ? object.dict : object);
  const lookDict = (dict, key) => {
    const value = dictOf(dict?.lookup(name(key)));
    return value instanceof PDFDict ? value : undefined;
  };
  const lookArray = (dict, key) => {
    const value = dict?.lookup(name(key));
    return value instanceof PDFArray ? value : undefined;
  };
  const items = (array) => (array ? array.asArray() : []);
  const isName = (value, text) => value === name(text);

  /** Return [ref, dictionary, inherited values] for every page, in order. */
  function readPages(doc) {
    const { context } = doc;
    const pages = [];
    const seen = new Set();
    const pending = [{ entry: doc.catalog.get(name("Pages")), inherited: {} }];
    while (pending.length) {
      const { entry, inherited } = pending.pop();
      const node = context.lookup(entry);
      if (!(node instanceof PDFDict)) continue;
      const values = { ...inherited };
      PAGE_KEYS.forEach((key) => {
        if (node.has(name(key))) values[key] = node.get(name(key));
      });
      const kids = lookArray(node, "Kids");
      if (kids) {
        // Only a group of pages can form a loop. The same page may be listed more than once.
        if (seen.has(node)) continue;
        seen.add(node);
        items(kids).slice().reverse().forEach((kid) => pending.push({ entry: kid, inherited: values }));
      } else pages.push({ ref: entry instanceof PDFRef ? entry : context.register(node), node, values });
    }
    if (!pages.length) throw problem(DAMAGED);
    return pages;
  }

  /** Read a name tree, such as the named destinations, into a map. */
  function readNameTree(context, tree) {
    const found = new Map();
    const seen = new Set();
    const pending = [tree];
    while (pending.length) {
      const node = context.lookup(pending.pop());
      if (!(node instanceof PDFDict) || seen.has(node)) continue;
      seen.add(node);
      const names = items(lookArray(node, "Names"));
      for (let index = 0; index + 1 < names.length; index += 2) {
        const key = context.lookup(names[index]);
        if (isText(key)) found.set(key.decodeText(), names[index + 1]);
      }
      pending.push(...items(lookArray(node, "Kids")));
    }
    return found;
  }

  function readDestinations(doc) {
    const names = lookDict(doc.catalog, "Names");
    const found = readNameTree(doc.context, names?.get(name("Dests")));
    lookDict(doc.catalog, "Dests")?.entries().forEach(([key, value]) => found.set(key.decodeText(), value));
    return found;
  }

  // Copying

  /** Copies objects from one document to another. A page that is left out becomes null wherever it is mentioned. */
  class Copier {
    constructor(source, target) {
      this.source = source.context;
      this.target = target.context;
      this.copies = new Map();
      this.pending = [];
      this.destinations = readDestinations(source);
    }

    link(ref, copy) {
      this.copies.set(ref, copy);
    }

    leaveOut(ref) {
      this.copies.set(ref, PDFNull);
    }

    /** Return the explicit target of a destination that may be a name, or undefined. */
    destination(value) {
      let found = this.source.lookup(value);
      if (isText(found) || found instanceof PDFName) found = this.source.lookup(this.destinations.get(found.decodeText()));
      if (found instanceof PDFDict) found = found.lookup(name("D"));
      return found instanceof PDFArray ? found : undefined;
    }

    /** Tell whether a link, bookmark or action leads to a page that was left out or does not exist. */
    isDeadEnd(dict) {
      const action = lookDict(dict, "A");
      if (action && !isName(action.lookup(name("S")), "GoTo")) return false;
      const value = action ? action.get(name("D")) : dict.get(name("Dest"));
      if (value === undefined) return false;
      const page = this.destination(value)?.get(0);
      return !(page instanceof PDFRef) || !(this.copies.get(page) instanceof PDFRef);
    }

    copy(value) {
      if (value instanceof PDFRef) return this.copyRef(value);
      if (value instanceof PDFDict) return this.copyDict(value);
      if (value instanceof PDFArray) {
        const copy = PDFArray.withContext(this.target);
        value.asArray().forEach((item) => copy.push(this.copy(item)));
        return copy;
      }
      if (value instanceof PDFStream) {
        if (!(value instanceof PDFRawStream)) throw problem(DAMAGED);
        return PDFRawStream.of(this.copyDict(value.dict), value.contents);
      }
      if (value instanceof PDFInvalidObject) throw problem(DAMAGED);
      return value;
    }

    copyRef(ref) {
      const known = this.copies.get(ref);
      if (known) return known;
      const value = this.source.lookup(ref);
      if (value === undefined) return PDFNull;
      // Known pages are linked in advance, so this one was left out or belongs to no page list.
      if (value instanceof PDFDict && isName(value.lookup(name("Type")), "Page")) return PDFNull;
      const copy = this.target.nextRef();
      this.copies.set(ref, copy);
      this.pending.push([copy, value]);
      return copy;
    }

    copyDict(dict, skipped) {
      const copy = PDFDict.withContext(this.target);
      const isGoTo = isName(dict.lookup(name("S")), "GoTo");
      dict.entries().forEach(([key, value]) => {
        const label = key.decodeText();
        if (skipped?.has(label)) return;
        if (label === "Dest" || (label === "D" && isGoTo)) {
          const target = this.destination(value);
          if (target) copy.set(key, this.copy(target));
          return;
        }
        const copied = this.copy(value);
        if (label === "Kids" && copied instanceof PDFArray) {
          const kept = PDFArray.withContext(this.target);
          copied.asArray().filter((kid) => kid !== PDFNull).forEach((kid) => kept.push(kid));
          copy.set(key, kept);
        } else if (copied !== PDFNull) copy.set(key, copied);
      });
      return copy;
    }

    /** Copy everything that the copied objects refer to. A queue avoids deep recursion on long chains. */
    finish() {
      while (this.pending.length) {
        const [ref, value] = this.pending.pop();
        this.target.assign(ref, this.copy(value));
      }
    }
  }

  /** A new file that pages from one or more documents are added to. */
  class Assembly {
    static async create() {
      return new Assembly(await PDFDocument.create({ updateMetadata: false }));
    }

    constructor(doc) {
      this.doc = doc;
      this.context = doc.context;
      this.kids = PDFArray.withContext(this.context);
      this.pagesRef = this.context.register(this.context.obj({ Type: "Pages", Kids: this.kids, Count: 0 }));
      doc.catalog.set(name("Pages"), this.pagesRef);
      this.bookmarks = [];
      this.fields = [];
      this.fieldNames = new Set();
      this.calculationOrder = [];
      this.form = null;
      this.layers = null;
      this.attachments = new Map();
    }

    /** Add pages by index. A page may repeat, and its copies share form fields. */
    add(source, order, { attachments = true, rotations = new Map() } = {}) {
      const { context } = this;
      const copier = new Copier(source, this.doc);
      const pages = readPages(source);
      const kept = new Set(order);
      pages.forEach(({ ref }) => copier.leaveOut(ref));
      kept.forEach((index) => copier.link(pages[index].ref, context.nextRef()));
      const fields = this.keepFields(source, copier, pages.filter((_page, index) => kept.has(index)));

      const annotations = new Map();
      const placed = new Set();
      order.forEach((index) => {
        const { ref, node, values } = pages[index];
        const copy = copier.copyDict(node, SKIPPED_PAGE_KEYS);
        Object.entries(values).forEach(([key, value]) => copy.set(name(key), copier.copy(value)));
        copy.set(name("Parent"), this.pagesRef);
        if (rotations.has(index)) rotate(copy, rotations.get(index));
        if (!annotations.has(index)) annotations.set(index, this.copyAnnotations(copier, node));
        if (annotations.get(index).length) copy.set(name("Annots"), context.obj(annotations.get(index).slice()));
        const target = placed.has(ref) ? context.nextRef() : copier.copies.get(ref);
        placed.add(ref);
        context.assign(target, copy);
        this.kids.push(target);
      });

      this.addForm(source, copier, fields);
      this.bookmarks.push(...this.copyBookmarks(copier, lookDict(source.catalog, "Outlines")));
      this.addLayers(source, copier);
      if (attachments) this.addAttachments(source, copier);
      copier.finish();
      this.nameFields(fields.map((ref) => context.lookup(copier.copies.get(ref))));
    }

    copyAnnotations(copier, node) {
      return items(lookArray(node, "Annots")).filter((entry) => {
        const annotation = dictOf(copier.source.lookup(entry));
        if (!(annotation instanceof PDFDict)) return false;
        return !isName(annotation.lookup(name("Subtype")), "Link") || !copier.isDeadEnd(annotation);
      }).map((entry) => copier.copy(entry));
    }

    /** Leave out fields that appear only on pages left out, and return the top-level fields that stay. */
    keepFields(source, copier, pages) {
      const visible = new Set(pages.flatMap(({ node }) => items(lookArray(node, "Annots"))));
      const seen = new Set();
      const keep = (ref) => {
        if (!(ref instanceof PDFRef) || seen.has(ref)) return false;
        seen.add(ref);
        const field = copier.source.lookup(ref);
        const kids = field instanceof PDFDict ? items(lookArray(field, "Kids")) : [];
        const stays = kids.map(keep).some(Boolean) || visible.has(ref);
        if (!stays) copier.leaveOut(ref);
        return stays;
      };
      return items(lookArray(lookDict(source.catalog, "AcroForm"), "Fields")).filter(keep);
    }

    addForm(source, copier, fields) {
      if (!fields.length) return;
      const form = lookDict(source.catalog, "AcroForm");
      const copy = copier.copyDict(form, new Set(["Fields", "CO", "XFA", "SigFlags", "DR"]));
      const resources = lookDict(form, "DR");
      this.fields.push(...fields.map((ref) => copier.copyRef(ref)));
      this.calculationOrder.push(...items(lookArray(form, "CO")).map((ref) => copier.copy(ref)).filter((ref) => ref !== PDFNull));
      if (!this.form) {
        this.form = copy;
        this.formResources = PDFDict.withContext(this.context);
        copy.set(name("DR"), this.formResources);
      } else {
        // The defaults of the first form apply to the whole file, so later fields carry their own.
        this.pendingDefaults = ["DA", "Q"].filter((key) => copy.has(name(key))).map((key) => [name(key), copy.get(name(key))]);
        if (copy.lookup(name("NeedAppearances")) === PDFBool.True) this.form.set(name("NeedAppearances"), PDFBool.True);
      }
      resources?.entries().forEach(([category, value]) => {
        const entries = copier.source.lookup(value);
        if (!(entries instanceof PDFDict)) return;
        let known = this.formResources.get(category);
        if (!known) {
          known = PDFDict.withContext(this.context);
          this.formResources.set(category, known);
        }
        entries.entries().forEach(([key, item]) => {
          if (!known.has(key)) known.set(key, copier.copy(item));
        });
      });
    }

    /** Fields that share a name also share a value, so two documents must not clash. */
    nameFields(fields) {
      const added = [];
      fields.forEach((field) => {
        (this.pendingDefaults || []).forEach(([key, value]) => {
          if (!field.has(key)) field.set(key, value);
        });
        const title = field.lookup(name("T"));
        if (!isText(title)) return;
        const original = title.decodeText();
        let unique = original;
        for (let number = 2; this.fieldNames.has(unique); number += 1) unique = `${original}_${number}`;
        if (unique !== original) field.set(name("T"), PDFHexString.fromText(unique));
        added.push(unique);
        this.fieldNames.add(unique);
      });
      this.pendingDefaults = null;
    }

    /** Return nested bookmarks, without those that only led to pages left out. */
    copyBookmarks(copier, outline) {
      const seen = new Set();
      const read = (parent) => {
        const found = [];
        let entry = parent?.lookup(name("First"));
        while (entry instanceof PDFDict && !seen.has(entry)) {
          seen.add(entry);
          const children = read(entry);
          const dead = copier.isDeadEnd(entry);
          if (!dead || children.length) {
            const skipped = ["Parent", "Prev", "Next", "First", "Last", "Count", "SE", ...(dead ? ["Dest", "A"] : [])];
            const count = entry.lookup(name("Count"));
            found.push({
              dict: copier.copyDict(entry, new Set(skipped)),
              children,
              open: count instanceof PDFNumber && count.asNumber() > 0,
            });
          }
          entry = entry.lookup(name("Next"));
        }
        return found;
      };
      return read(outline);
    }

    writeBookmarks() {
      if (!this.bookmarks.length) return;
      const { context } = this;
      /** Link siblings together and return how many entries show when the parent is open. */
      const write = (parentRef, parent, entries) => {
        const refs = entries.map(() => context.nextRef());
        let shown = entries.length;
        entries.forEach(({ dict, children, open: isOpen }, index) => {
          dict.set(name("Parent"), parentRef);
          if (index > 0) dict.set(name("Prev"), refs[index - 1]);
          if (index + 1 < refs.length) dict.set(name("Next"), refs[index + 1]);
          context.assign(refs[index], dict);
          if (!children.length) return;
          const inside = write(refs[index], dict, children);
          dict.set(name("Count"), PDFNumber.of(isOpen ? inside : -inside));
          if (isOpen) shown += inside;
        });
        parent.set(name("First"), refs[0]);
        parent.set(name("Last"), refs[refs.length - 1]);
        return shown;
      };
      const outline = context.obj({ Type: "Outlines" });
      const ref = context.register(outline);
      outline.set(name("Count"), PDFNumber.of(write(ref, outline, this.bookmarks)));
      this.doc.catalog.set(name("Outlines"), ref);
    }

    /** Keep layer settings, because a hidden layer must stay hidden. */
    addLayers(source, copier) {
      const layers = lookDict(source.catalog, "OCProperties");
      if (!layers) return;
      const settings = lookDict(layers, "D");
      const all = items(lookArray(layers, "OCGs"));
      let hidden = items(lookArray(settings, "OFF"));
      if (isName(settings?.lookup(name("BaseState")), "OFF")) {
        const shown = new Set(items(lookArray(settings, "ON")));
        hidden = all.filter((ref) => !shown.has(ref));
      }
      this.layers ||= { OCGs: [], OFF: [], Order: [], AS: [], Locked: [], RBGroups: [] };
      this.layers.OCGs.push(...all.map((ref) => copier.copy(ref)));
      this.layers.OFF.push(...hidden.map((ref) => copier.copy(ref)));
      ["Order", "AS", "Locked", "RBGroups"].forEach((key) => {
        this.layers[key].push(...items(lookArray(settings, key)).map((item) => copier.copy(item)));
      });
    }

    addAttachments(source, copier) {
      const files = readNameTree(source.context, lookDict(source.catalog, "Names")?.get(name("EmbeddedFiles")));
      files.forEach((value, title) => {
        let unique = title;
        for (let number = 2; this.attachments.has(unique); number += 1) unique = `${title} (${number})`;
        this.attachments.set(unique, copier.copy(value));
      });
    }

    keepInformation(source) {
      const copier = new Copier(source, this.doc);
      const { Info } = source.context.trailerInfo;
      if (Info) this.context.trailerInfo.Info = copier.copy(Info);
      ["Lang", "ViewerPreferences"].forEach((key) => {
        const value = source.catalog.get(name(key));
        if (value) this.doc.catalog.set(name(key), copier.copy(value));
      });
      copier.finish();
    }

    save() {
      const { catalog } = this.doc;
      const { context } = this;
      context.lookup(this.pagesRef).set(name("Count"), PDFNumber.of(this.kids.size()));
      this.writeBookmarks();
      if (this.form) {
        this.form.set(name("Fields"), context.obj(this.fields));
        if (this.calculationOrder.length) this.form.set(name("CO"), context.obj(this.calculationOrder));
        catalog.set(name("AcroForm"), context.register(this.form));
      }
      if (this.layers) {
        const { OCGs, ...settings } = this.layers;
        const used = Object.fromEntries(Object.entries(settings).filter(([, value]) => value.length));
        catalog.set(name("OCProperties"), context.obj({ OCGs, D: used }));
      }
      if (this.attachments.size) {
        // A name tree must be sorted by its raw bytes.
        const encoded = [...this.attachments].map(([title, value]) => [PDFHexString.fromText(title), value]);
        encoded.sort(([first], [second]) => (first.asString() < second.asString() ? -1 : 1));
        catalog.set(name("Names"), context.obj({ EmbeddedFiles: { Names: encoded.flat() } }));
      }
      return write(this.doc);
    }
  }

  // Writing

  function rotate(page, degrees) {
    const current = page.lookup(name("Rotate"));
    const turned = ((current instanceof PDFNumber ? current.asNumber() : 0) + degrees) % 360;
    page.set(name("Rotate"), PDFNumber.of((turned + 360) % 360));
  }

  function write(doc) {
    return doc.save({ addDefaultPage: false, updateFieldAppearances: false });
  }

  /** Remove objects that nothing refers to, so deleted content does not stay hidden in the file. */
  function removeUnused(doc) {
    const { context } = doc;
    const { Root, Info } = context.trailerInfo;
    const used = new Set();
    const pending = [Root, Info];
    while (pending.length) {
      const value = pending.pop();
      if (value instanceof PDFRef) {
        if (used.has(value)) continue;
        used.add(value);
        pending.push(context.lookup(value));
      } else if (value instanceof PDFInvalidObject) throw problem(DAMAGED);
      else if (value instanceof PDFArray) pending.push(...value.asArray());
      else if (dictOf(value) instanceof PDFDict) pending.push(...dictOf(value).values());
    }
    context.enumerateIndirectObjects().forEach(([ref]) => {
      if (!used.has(ref)) context.delete(ref);
    });
  }

  // Tools

  async function join(files, { password } = {}) {
    if (!files.length) throw problem("Upload at least one PDF.");
    const assembly = await Assembly.create();
    for (const { name: filename, bytes } of files) {
      try {
        const source = await open(bytes, password);
        assembly.add(source, readPages(source).map((_page, index) => index));
      } catch (error) {
        throw problem(`${filename}: ${error.friendly ? error.message : DAMAGED}`);
      }
    }
    return assembly.save();
  }

  async function organize(bytes, settings = {}) {
    const source = await open(bytes, settings.password);
    const total = readPages(source).length;
    const removed = new Set(parseSequence(settings.remove_pages, total, "remove pages", false));
    const order = parseSequence(settings.page_order, total, "page order", true).filter((page) => !removed.has(page));
    const rotations = new Map();
    [["rotate_right", 90], ["rotate_left", 270], ["rotate_180", 180]].forEach(([key, degrees]) => {
      parseSequence(settings[key], total, key.replace("_", " "), false).forEach((page) => rotations.set(page, degrees));
    });
    if (!order.length) throw problem("Your settings remove every page. Keep at least one page.");
    const assembly = await Assembly.create();
    assembly.add(source, order, { rotations });
    assembly.keepInformation(source);
    return assembly.save();
  }

  async function split(bytes, { password, ranges } = {}) {
    const source = await open(bytes, password);
    const parts = [];
    for (const { label, pages } of parseRanges(ranges, readPages(source).length)) {
      const assembly = await Assembly.create();
      assembly.add(source, pages, { attachments: false });
      parts.push({ label, bytes: await assembly.save() });
    }
    return parts;
  }

  async function rotatePages(bytes, { password, pages, degrees = 90 } = {}) {
    const doc = await open(bytes, password);
    const all = readPages(doc);
    const turn = Number(degrees);
    if (![90, 180, 270].includes(turn)) throw problem("Choose 90, 180, or 270 degrees.");
    const turned = new Set();
    parseSequence(pages, all.length, "pages to rotate", true).forEach((index) => {
      const { node, values } = all[index];
      if (turned.has(node)) return;
      turned.add(node);
      if (values.Rotate && !node.has(name("Rotate"))) node.set(name("Rotate"), values.Rotate);
      rotate(node, turn);
    });
    removeUnused(doc);
    return write(doc);
  }

  /** Library errors mean nothing to the person using the tool, so describe the file instead. */
  const explained = (tool) => async (...input) => {
    try {
      return await tool(...input);
    } catch (error) {
      throw error.friendly ? error : problem(DAMAGED);
    }
  };

  root.DocOSPages = { join: explained(join), organize: explained(organize), split: explained(split), rotate: explained(rotatePages) };
})(typeof self === "undefined" ? globalThis : self);
