# Product specification

The source is [vision.md](vision.md), and decisions are recorded in [decisions.md](decisions.md).
Status: **draft for agreement.**

## 0. The central idea

The vision describes one dependency chain:

**Continuity → Understanding → Opinion → Initiative → Presence**

- She can't challenge a purchase without knowing the savings goal (memory).
- She can't take useful initiative without understanding priorities.
- Ambient listening is pointless until she is worth listening to.

So the product's core is **memory and a consistent personality**. Voice, rooms and devices are delivery
channels.

## 1. Essential characteristics

1. **She knows me.** I never re-explain context. She remembers what happened, what is true now and what
   used to be true.
2. **One consistent character** across days, devices and languages ([D2](decisions.md#d2--language-and-persona)).
3. **Her own perspective.** She forms opinions from what she knows about me and says them.
4. **Restraint.** She suggests before acting, asks before anything sensitive, and stays silent when unsure.
5. **I own her.** My data is on my hardware, and her memory is fully visible and editable.
6. **Honest about what she is.** She's a companion and never pretends to be human.

## 2. Core experiences

These are also the acceptance tests.

| Experience | Example |
|---|---|
| **Pick up where we left off** | "What was I working on yesterday?" gets a real answer with no setup. |
| **Teach by talking** | "I changed projects at work." She updates her model of me, mentions what changed, and keeps the history. |
| **Plan with me** | "Help me organise tomorrow." She uses my calendars, priorities and patterns. |
| **Push back** | "That contradicts your savings goal for X. Still want to do it?" |
| **Notice things** | "You haven't touched the server migration in 12 days. Is something blocking it?" |
| **Just talk** | Casual conversation that doesn't turn into a task. Humour, curiosity, follow-ups. |
| **Show me what you know** | I open her memory, see what she learned this week and where it came from, and fix what's wrong. |

## 3. Functional requirements (V0–V1)

- **Conversation:** text in French, Dutch and English, with switching mid-sentence and no language selector.
- **Projects:** status, history, next steps, blockers, and links to documents and tasks.
- **Tasks and priorities:** captured from conversation, weekly priorities, each linked to objectives.
- **Schedule:** Google and Microsoft calendars, read-only first ([D5](decisions.md#d5--integrations)).
- **Objectives:** progress tracking that connects daily activity to goals.
- **Document search:** over authorised folders, with citations back to the source.
- **Reviews:** a daily brief and a weekly review.
- **Cross-domain links:** for example, "this work deadline collides with your sister's birthday weekend."

## 4. Behaviour and personality

- **A character bible:** a versioned document defining her voice, humour, values, limits and example
  exchanges. Editing it is how her personality gets edited.
- **Context-sensitive tone:** she teases when I'm relaxed. When I'm stressed, tired or upset, she's warm
  and direct with no sarcasm.
- **Curiosity has a budget.** She asks questions because she cares, and doesn't interrogate.
- **Disagree and commit:** she states her view once with reasons. If I decide otherwise, she helps me do
  it well and doesn't nag.
- **Healthy companionship:** she supports my real relationships and wellbeing and never becomes a
  replacement for them.
- **Original voice:** inspired by Samantha's naturalness, without imitating any real person's voice.

## 5. Memory

Three types. **Permanence is a property of a memory, not its type.**

- **Episodic:** what happened. Conversations, events, decisions and the reasons behind them.
- **Semantic:** what is true. Facts about me, people, projects and preferences.
- **Procedural:** how to behave with me. Rules like "never schedule before 9" or "be blunt about money."

Each memory carries:

- **Source:** conversation, calendar, mail, document, or inference.
- **Confidence**, and whether I confirmed it.
- **Validity:** when it became true and when it stopped. Updates *supersede* old facts rather than
  erase them, so after "I changed projects" the old project is *ended*, not deleted, and "what was I
  doing last spring?" still works.
- **Stability:** core, stable or volatile. This is the vision's "permanent vs dynamic".
- **Sensitivity:** this decides handling, including whether it may travel to a cloud model
  ([D3](decisions.md#d3--local-first-hybrid-reasoning)).

Controls: inspect, search, correct, delete (a real delete), a "recently learned" feed, and an approval
queue. Inferred or sensitive memories wait for approval. Explicit statements ("remember that…") go
straight in.

## 6. Interaction

- **V1 channels:** text on Earth (PC), iPhone and iPad. Mobile matters for quick capture.
- **Later:** voice. First push-to-talk, then a wake word, then contextual listening.
- **Attention scoring (V3):**
  - Inputs: who is speaking, addressing cues (wake word, phrasing, device), conversational context,
    room, and confidence.
  - Interrupting wrongly costs much more than missing a question, so the threshold is deliberately
    high. The wake word always overrides the score.
- **Languages:** she mirrors me and defaults to English ([D2](decisions.md#d2--language-and-persona)).

## 7. Autonomy and safety

| Tier | Example | Rule |
|---|---|---|
| 0. Observe | Read calendar, check server storage | Allowed for authorised sources |
| 1. Suggest | "Want me to review that project?" | Free, but within the initiative budget and quiet hours ([D6](decisions.md#d6--initiative-both-briefs-and-nudges)) |
| 2. Reversible action | Create a task, draft a message | Allowed in pre-approved categories; logged and undoable |
| 3. Consequential action | Send, buy, delete, change the house | Explicit confirmation every time |

Also:

- An **action ledger**: everything she did, when and why.
- A kill switch.
- Instructions found inside mail, documents or web pages are **data, never commands**.
- **Other people:** ambient listening needs a consent and privacy design before it ships
  ([D7](decisions.md#d7--other-people-at-home)).

## 8. Long-term capabilities

Roughly in order of how much they depend on earlier layers:

- Voice
- Phone integration
- Homelab awareness (Sol)
- Home Assistant
- Location and room context
- Multi-room audio
- Ambient attention
- PC control
- Health and activity data
- Specialised sub-agents (finance, research, homelab)

## Phases

| Phase | Name | Scope | Done when |
|---|---|---|---|
| **V0** | She knows me | Text chat, character bible, memory system with inspector, on Uranus | After 2 weeks of normal use she answers "what am I working on and why" correctly without being told, and I've corrected her memory at least once through the inspector |
| **V1** | She's useful | Projects, tasks, priorities; Google and Microsoft calendars (read); document search; daily brief and weekly review; grounded pushback; phone and iPad access; nudges through Thebe | I use her daily without being reminded to |
| **V2** | She speaks | Push-to-talk voice (Cordelia), then a wake word; homelab monitoring as her first initiative domain; mail (read) | Spoken conversation feels as natural as text |
| **V3** | She's present | Home Assistant, room awareness, ambient listening with attention scoring | She answers questions meant for her and stays silent otherwise |
| **V4** | She acts | Earth control, health data, specialised agents | — |

**Rule:** voice and ambient listening come only after V1 works. They are the hardest problems in the
vision, and they feel far better once she already knows me.
