// What Ariel says out loud: her streamed text cut into sentences, cleaned of what shouldn't be read
// (links, markdown, code). Pure functions; runs in the browser (window.ArielSpeech) and in Node for tests.
(function (root) {
  const MIN = 24;     // don't send tiny fragments: "Ah." waits for the next sentence
  const MAX = 400;    // a very long sentence is cut at a comma or a space

  // Text → what a voice should say: no URLs, no markdown marks, no code.
  function speakable(text) {
    return text
      .replace(/```[\s\S]*?```/g, " ")              // code blocks
      .replace(/`([^`]*)`/g, "$1")                   // inline code: keep the word
      .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")     // [label](url) → label
      .replace(/https?:\/\/\S+/g, " ")               // bare links
      .replace(/^\s{0,3}#{1,6}\s+/gm, "")            // headings
      .replace(/^\s*[-*•]\s+/gm, "")                 // bullets
      .replace(/[*_~]{1,3}([^*_~]+)[*_~]{1,3}/g, "$1") // emphasis
      .replace(/\s+/g, " ")
      .trim();
  }

  // True while a « … » or “ … ” quotation opened in `text` hasn't been closed yet.
  function insideQuote(text) {
    const count = (re) => (text.match(re) || []).length;
    return count(/«/g) > count(/»/g) || count(/“/g) > count(/”/g);
  }

  // Incremental splitter: feed deltas as they stream, get complete sentences back; flush() at the end.
  function splitter() {
    let buffer = "";
    const out = [];
    function take(force) {
      for (;;) {
        // a sentence ends at . ! ? … (optionally followed by quotes/brackets) then whitespace, or at a blank line
        const re = /([.!?…]+["»”’)\]]*)\s+|\n\s*\n/g;
        let cut = -1, m;
        while ((m = re.exec(buffer))) {
          const end = m.index + m[0].length, head = buffer.slice(0, end);
          if (insideQuote(head)) continue;  // « c'est fini ! » et… : not the end of the sentence
          if (speakable(head).length >= MIN) { cut = end; break; }
        }
        if (cut < 0 && buffer.length > MAX) {
          const soft = Math.max(buffer.lastIndexOf(", ", MAX - 2), buffer.lastIndexOf(" ", MAX - 1));
          cut = soft > MIN ? soft + 1 : MAX;
        }
        if (cut < 0) break;
        const s = speakable(buffer.slice(0, cut));
        buffer = buffer.slice(cut);
        if (s) out.push(s);
      }
      if (force) {
        const s = speakable(buffer);
        buffer = "";
        if (s) out.push(s);
      }
      return out.splice(0);
    }
    return { feed: (delta) => { buffer += delta; return take(false); }, flush: () => take(true) };
  }

  // Conversation mode hears the room, including Ariel's own voice from the speakers. True when `heard` is
  // mostly words she has just said: an echo, not Boris. Short fragments (1–2 words) can't be told apart
  // and count as echo while she speaks.
  function echo(heard, spoken) {
    const words = (t) => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().match(/[a-z0-9]+/g) || [];
    const h = words(heard), said = new Set(words(spoken.join(" ")));
    if (h.length <= 2) return true;
    return h.filter((w) => said.has(w)).length / h.length >= 0.6;
  }

  const api = { speakable, splitter, echo };
  if (typeof module !== "undefined") module.exports = api;
  else root.ArielSpeech = api;
})(typeof window !== "undefined" ? window : globalThis);
