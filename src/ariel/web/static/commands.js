// Ariel's commands: one list for typed commands ("/palette b") and spoken ones ("stop", "réfléchis bien").
// This file only recognises commands; each page supplies what they do. The spoken forms are used by the
// voice page; the "think harder" prefixes also work typed. Runs in the browser (window.ArielCommands)
// and in Node for tests (tests/commands.test.mjs).
(function (root) {
  const COMMANDS = [
    { name: "help", aliases: ["aide", "hulp", "?"], help: "list the commands" },
    { name: "new", aliases: ["nouveau", "nieuw"], help: "start a new conversation",
      spoken: ["nouvelle conversation", "new conversation", "nieuw gesprek", "on recommence"] },
    { name: "deep", aliases: ["reflechis", "denk"], args: "[message]",
      help: "think harder (Opus) for one message; without a message, arms THINK.DEEP",
      prefix: ["réfléchis bien", "think carefully", "think hard", "denk goed na", "prends ton temps"] },
    { name: "stop", aliases: ["arrete"], help: "stop Ariel mid-reply (Esc does it too)",
      spoken: ["stop", "arrête", "arrête-toi", "stop maar", "hou op", "ça suffit", "that's enough"] },
    { name: "silence", aliases: ["mute", "stil"], help: "voice off, text only (voice page)",
      spoken: ["silence", "mute", "stil", "tais-toi", "be quiet", "wees stil"] },
    { name: "voice", aliases: ["voix", "stem"], help: "voice back on (voice page)",
      spoken: ["parle", "tu peux parler", "speak", "voice on", "praat maar"] },
    { name: "converse", aliases: ["conversation", "conv", "gesprek"], help: "conversation mode on/off: hands-free (voice page)",
      spoken: ["mode conversation", "conversation mode", "gespreksmodus", "on discute"] },
    { name: "palette", aliases: ["pal"], args: "a | b | c | reset", help: "change the colours in this browser" },
    { name: "memory", aliases: ["mem", "memoire", "geheugen"], help: "open the memory page" },
    { name: "work", aliases: ["projects", "projets", "projecten", "tasks", "taches", "taken"], help: "open projects and tasks" },
    { name: "status", aliases: ["etat"], help: "what Ariel is running on right now" },
  ];

  // Lowercase, no accents, punctuation as spaces: "Arrête-toi !" → "arrete toi".
  const normalize = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, " ").trim();

  const byName = new Map();
  for (const c of COMMANDS) for (const n of [c.name, ...(c.aliases || [])]) byName.set(n === "?" ? "?" : normalize(n), c);

  // "/palette b" → {command, arg: "b"}; "//text" and plain text → null (a message, not a command).
  function parseTyped(text) {
    const t = text.trim();
    if (!t.startsWith("/") || t.startsWith("//")) return null;
    const [, name, arg = ""] = /^\/(\S*)\s*([\s\S]*)$/.exec(t);
    const command = byName.get(name === "?" ? "?" : normalize(name)) || null;
    return command ? { command, arg: arg.trim() } : { command: null, name };
  }

  // A "think harder" prefix at the start of a message: "Réfléchis bien : je change de job ?" →
  // {command: deep, arg: "je change de job ?"}. An optional leading "Ariel," is allowed.
  function matchPrefix(text) {
    const words = text.trim().split(/\s+/);
    const skip = words.length && normalize(words[0]) === "ariel" ? 1 : 0;
    const deep = byName.get("deep");
    for (const p of [...deep.prefix].sort((a, b) => b.length - a.length)) {
      const n = normalize(p).split(" ").length;
      if (normalize(words.slice(skip, skip + n).join(" ")) === normalize(p)) {
        return { command: deep, arg: words.slice(skip + n).join(" ").replace(/^[\s,:;.!?—-]+/, "") };
      }
    }
    return null;
  }

  // A whole spoken utterance that is a command ("Ariel, stop !"), or a "think harder" prefix.
  // Only the whole utterance counts: "stop" inside a sentence is just a word.
  function matchSpoken(transcript) {
    let n = normalize(transcript);
    if (n.startsWith("ariel ")) n = n.slice(6);
    for (const c of COMMANDS) if ((c.spoken || []).some((s) => normalize(s) === n)) return { command: c, arg: "" };
    return matchPrefix(transcript);
  }

  function helpLines() {
    return COMMANDS.map((c) => {
      const typed = "/" + c.name + (c.args ? " " + c.args : "");
      const said = (c.spoken || c.prefix || []).slice(0, 3).map((s) => "“" + s + "”").join(" · ");
      return typed.padEnd(22) + c.help + (said ? "\n" + " ".repeat(22) + "say: " + said : "");
    });
  }

  // Commands starting with what's typed so far, for the hint under the input.
  function suggest(text) {
    const m = /^\/(\S*)$/.exec(text.trim());
    if (!m) return [];
    const start = normalize(m[1]);
    return COMMANDS.filter((c) => [c.name, ...(c.aliases || [])].some((n) => normalize(n).startsWith(start)));
  }

  const api = { COMMANDS, normalize, parseTyped, matchPrefix, matchSpoken, helpLines, suggest };
  if (typeof module !== "undefined") module.exports = api;
  else root.ArielCommands = api;
})(typeof window !== "undefined" ? window : globalThis);
