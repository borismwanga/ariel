// Tests for the command list (src/ariel/web/static/commands.js). Run: node --test tests/
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const C = createRequire(import.meta.url)("../src/ariel/web/static/commands.js");
const name = (r) => r && r.command && r.command.name;

test("typed commands, aliases and arguments", () => {
  assert.equal(name(C.parseTyped("/palette b")), "palette");
  assert.equal(C.parseTyped("/pal B").arg, "B");
  assert.equal(name(C.parseTyped("/nouveau")), "new");
  assert.equal(name(C.parseTyped("/mémoire")), "memory");
  assert.equal(name(C.parseTyped("/?")), "help");
  assert.equal(C.parseTyped("/deep should I move?").arg, "should I move?");
  assert.deepEqual(C.parseTyped("/nonsense x"), { command: null, name: "nonsense" });
});

test("messages are not commands", () => {
  assert.equal(C.parseTyped("hello"), null);
  assert.equal(C.parseTyped("//palette is a word"), null);  // // sends the text as a message
});

test("spoken commands only as the whole utterance, any language, any punctuation", () => {
  assert.equal(name(C.matchSpoken("Stop !")), "stop");
  assert.equal(name(C.matchSpoken("Ariel, arrête-toi.")), "stop");
  assert.equal(name(C.matchSpoken("Hou op")), "stop");
  assert.equal(name(C.matchSpoken("Nouvelle conversation")), "new");
  assert.equal(name(C.matchSpoken("nieuw gesprek")), "new");
  assert.equal(name(C.matchSpoken("Tais-toi")), "silence");
  assert.equal(C.matchSpoken("I can't stop thinking about it"), null);
  assert.equal(C.matchSpoken("silence is golden, right?"), null);
});

test("think-harder prefixes keep the rest of the message intact", () => {
  const r = C.matchSpoken("Réfléchis bien : est-ce que je devrais accepter cette offre ?");
  assert.equal(name(r), "deep");
  assert.equal(r.arg, "est-ce que je devrais accepter cette offre ?");
  assert.equal(C.matchPrefix("Ariel, think carefully, should I move?").arg, "should I move?");
  assert.equal(C.matchPrefix("Denk goed na: moet ik verhuizen?").arg, "moet ik verhuizen?");
  assert.equal(C.matchPrefix("Je réfléchis à un cadeau"), null);
});

test("help and suggestions", () => {
  assert.equal(C.helpLines().length, C.COMMANDS.length);
  assert.deepEqual(C.suggest("/pa").map((c) => c.name), ["palette"]);
  assert.deepEqual(C.suggest("hello"), []);
});
