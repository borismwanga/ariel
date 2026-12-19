# Vision

The original project vision, as I wrote it on 2026-12-18, before Ariel had a name. Keep this file as
written. Interpretations and changes belong in [spec.md](spec.md) and [decisions.md](decisions.md).

---

## 1. The vision

I want to create an intelligent personal AI companion and digital assistant.

I don't want another chatbot, a simple voice assistant or a collection of automation commands.

I want an intelligent system that gradually gets to know me, understands my life, remembers my projects,
helps me organise my work and personal activities, and eventually interacts with my entire digital and
physical environment.

The long-term experience should feel natural, similar to the relationship between Theodore and Samantha
in *Her*, combined with the capabilities of JARVIS.

My references include:

- *Her* — natural conversation and contextual understanding.
- JARVIS — intelligence, usefulness and orchestration.
- HAL 9000 — calm, distinctive voice and presence.
- *Ex Machina* — personality and conversational depth.
- Tinker Bell — playful, curious and slightly mischievous personality.

The assistant should also fit into my broader personal technology ecosystem, **OrreryOS**, which follows
a minimalist, futuristic, space-inspired aesthetic.

## 2. Personality and identity

I envision a feminine assistant.

Her personality should be:

- Warm and approachable.
- Calm and intelligent.
- Naturally humorous.
- Curious and observant.
- Slightly playful and mischievous.
- Sometimes sarcastic, but never unnecessarily rude.
- Protective without being controlling.
- Independent in her reasoning.
- Familiar and comfortable in conversation.

I want a personality inspired by Tinker Bell: someone who can tease me, make jokes, react to situations,
show curiosity and have a distinctive conversational style.

I don't want a robotic assistant that responds with generic sentences.

She should be able to:
- Make spontaneous jokes.
- React naturally to things I say.
- Remember previous discussions.
- Refer to previous experiences when relevant.
- Ask questions out of curiosity or to clarify something.
- Have informal conversations without everything becoming a task.
- Adapt her conversational style to the situation.

The relationship dynamic is inspired by Peter Pan and Tinker Bell.

I want a familiar and trusted companion, while remaining transparent about her nature as an AI.

## 3. Voice and conversation

I want a natural female voice.

My preferred voice characteristics:

- British English accent.
- Calm and soft.
- Natural intonation.
- Conversational rhythm.
- Subtle hesitations and natural reactions.
- Expressiveness without exaggerated acting.

I particularly appreciate how naturally Samantha speaks in *Her*.

The goal is to make conversations feel fluid and spontaneous rather than like traditional
voice-assistant interactions.

The assistant must understand French, Dutch and English.

French is my primary language, but I regularly switch between these languages, sometimes within the same
sentence.

She must understand multilingual conversations without forcing me to select a language.

## 4. Understanding and listening

I want the assistant to eventually be available across multiple devices.

I want two complementary interaction mechanisms.

### Continuous contextual listening

The assistant should be able to understand the relevant context around her without requiring me to
address her by name every time.

For example:

If I am in the living room and say:

"Turn on the lights."

She should understand which lights I am referring to based on my location and available context.

Another example:

I am talking with someone about going out. During that conversation, I ask:

"What is the temperature outside, and what should I wear?"

The assistant should be able to understand when that question is intended for her.

### Direct interaction

I should also be able to explicitly call her using a wake word that I will choose later.

This should establish that I am addressing her directly.

### Attention and silence

The assistant must distinguish between conversations intended for her and conversations between other
people.

I want to explore an attention-scoring mechanism that considers:
- Who is speaking.
- Whether I am addressing the assistant.
- The conversational context.
- My location.
- The confidence that a request is intended for her.

She must not interrupt conversations unnecessarily.

If she is unsure whether I am talking to her, she should remain silent.

Silence should be an intentional part of her interaction design.

## 5. Personal understanding and memory

One of the most important aspects is the ability to know me.

I want to gradually give the assistant access to relevant personal information and authorised data
sources.

She should understand:

- My identity.
- My professional life.
- My personal life.
- My projects.
- My objectives.
- My habits.
- My preferences.
- My daily tasks.
- My plans and priorities.
- My personal documents.
- Relevant information from authorised applications, potentially including health and activity data.

I want to communicate naturally to teach her new information.

For example:

"I've changed projects at work. I'm now responsible for something different."

She should understand that her previous information is no longer accurate and update her knowledge
accordingly.

I envision two principal memory categories.

### Permanent memory

Information that should remain stable:
- Identity.
- Important personal information.
- Fundamental preferences.
- Important rules.
- Long-term context.

### Dynamic memory

Information that changes:
- Current projects.
- Professional responsibilities.
- Personal goals.
- Habits.
- Tasks.
- Plans.
- Personal statistics.
- Changing preferences.

Information should be updated when reliable connected sources change.

### Memory transparency

I must always remain in control of what the assistant remembers.

I want to be able to:
- Inspect memories.
- Understand where information came from.
- Correct inaccurate information.
- Approve or reject proposed memories when appropriate.
- Delete information.
- See what has recently been learned.

Memory should evolve naturally through conversations, not exclusively through manual data entry.

## 6. Reasoning and independent opinions

I don't want an AI that simply agrees with me.

I want independent reasoning capabilities.

The assistant should be able to:
- Challenge my assumptions.
- Disagree with my decisions.
- Identify mistakes.
- Explain why she disagrees.
- Compare alternatives.
- Identify contradictions between my actions and objectives.
- Recognise patterns in my behaviour.
- Suggest better approaches.

For example:

If I want to purchase something expensive while saving for an important project, she should be able to
remind me of my priorities and challenge the decision.

She should not be afraid to tell me that she thinks I am wrong.

However, she must not become argumentative or controlling.

## 7. Reasoning, initiative and autonomy

The assistant should have different levels of autonomy.

**Execution** — Perform explicitly authorised, low-risk tasks.

**Planning** — Help organise my day, projects and priorities.

**Reasoning** — Analyse situations, compare options and provide meaningful recommendations.

**Controlled initiative** — Notice relevant situations and proactively suggest actions.

For example:

"I noticed that you haven't made progress on this project recently. Would you like us to review what is
blocking it?"

Or:

"Your server storage is getting low. I could help identify old backups that might be safe to remove."

The assistant must suggest, explain and request permission before important or sensitive actions.

I remain responsible for final decisions.

## 8. Personal assistant capabilities

The initial purpose is to become a genuinely useful personal assistant.

The first major responsibilities should involve:

- Understanding my professional and personal projects.
- Remembering their history and current status.
- Managing my tasks.
- Helping me organise my schedule.
- Understanding my priorities.
- Keeping track of my objectives.
- Searching my personal information and documents.
- Helping me make decisions.
- Following ongoing discussions.
- Reminding me of relevant information.
- Connecting information from different areas of my life.

For instance, I want to be able to ask:

"What was I working on yesterday?"

"What are my priorities this week?"

"What's left to finish on this project?"

"Am I making progress towards my current objectives?"

"Can you help me organise tomorrow?"

I should not need to explain the entire context every time.

The assistant should maintain continuity.

## 9. Local-first philosophy

Privacy and ownership are fundamental.

I want the assistant to operate primarily on my own hardware, with my personal information and memories
remaining under my control.

The system should be modular, extensible and designed to support additional hardware and integrations
over time.

The first version should focus on personal assistance, memory, reasoning and productivity.

Future capabilities can include:

- PC control.
- Smartphone integration.
- Home automation.
- Home Assistant.
- Personal applications.
- Multi-room microphones and speakers.
- Environmental awareness.
- Additional specialised agents.

These are long-term capabilities, not requirements that must all be implemented immediately.

## 10. Development philosophy

Build the system progressively.

I want to understand the architecture and the reasoning behind important decisions.

Don't overwhelm the first version with unnecessary complexity.

Prioritise the features that bring the assistant closer to the intended experience.

Do not confuse building an intelligent personal assistant with simply connecting an LLM to a collection
of APIs.

The objective is a coherent system with:
- A consistent personality.
- Contextual understanding.
- Persistent and evolving memory.
- Independent reasoning.
- Controlled initiative.
- Natural interaction.
- Long-term continuity.
