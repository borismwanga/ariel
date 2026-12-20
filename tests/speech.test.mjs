// Tests for what Ariel says aloud (src/ariel/web/static/speech.js). Run: node --test "tests/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const S = createRequire(import.meta.url)("../src/ariel/web/static/speech.js");

function speak(deltas) {
  const sp = S.splitter(), out = [];
  for (const d of deltas) out.push(...sp.feed(d));
  return [...out, ...sp.flush()];
}

test("streamed text becomes whole sentences, as soon as each one ends", () => {
  const sp = S.splitter();
  assert.deepEqual(sp.feed("Hello, Boris. Saturday evening, nothing urg"), []);  // first is too short alone
  assert.deepEqual(sp.feed("ent, I hope. How's"), ["Hello, Boris. Saturday evening, nothing urgent, I hope."]);
  assert.deepEqual(sp.flush(), ["How's"]);
});

test("short reactions wait for the next sentence instead of being sent alone", () => {
  assert.deepEqual(speak(["Ah non. ", "Raconte-moi, c'était quoi le pire moment ? ", "Vas-y."]),
    ["Ah non. Raconte-moi, c'était quoi le pire moment ?", "Vas-y."]);
});

test("quotes and French guillemets stay with their sentence", () => {
  assert.deepEqual(speak(["« It's really nice though », ça fait beaucoup de travail. Tu ne trouves pas ? "]),
    ["« It's really nice though », ça fait beaucoup de travail.", "Tu ne trouves pas ?"]);
  assert.deepEqual(speak(["Elle a dit « c'est fini ! » et elle est partie sans un mot. Voilà."]),
    ["Elle a dit « c'est fini ! » et elle est partie sans un mot.", "Voilà."]);
});

test("links, markdown and code are not read aloud", () => {
  assert.equal(S.speakable("See **this** [page](https://x.be/a) or https://y.be/b now."), "See this page or now.");
  assert.equal(S.speakable("Run `pveversion`:\n```\napt update\n```\nDone."), "Run pveversion: Done.");
  assert.equal(S.speakable("## Plan\n- first\n- second"), "Plan first second");
});

test("her own voice heard back is echo; Boris talking over her is not", () => {
  const spoken = ["Demain il fera gris et doux, autour de huit degrés.", "Une veste avec capuche suffira."];
  assert.equal(S.echo("il fera gris et doux autour de huit", spoken), true);
  assert.equal(S.echo("une veste avec capuche", spoken), true);
  assert.equal(S.echo("ok", spoken), true);                                      // too short to tell
  assert.equal(S.echo("attends, et pour samedi alors ?", spoken), false);
  assert.equal(S.echo("Ariel stop, je dois partir maintenant", spoken), false);
});

test("a very long sentence is cut at a comma, never sent whole", () => {
  const long = "word, ".repeat(120);
  const parts = speak([long]);
  assert.ok(parts.length >= 2);
  assert.ok(parts.every((p) => p.length <= 400));
});
