# Naming

Ariel follows the Sol naming convention (see `sol/docs/naming.md`): star → planets → moons, and every
name describes the role rather than the software.

## Where Ariel sits

| Level | Body | What it is |
|---|---|---|
| Star | **Sol** | Physical server (Proxmox) |
| Planet | **Uranus** | The AI host. In V0 that is the MacBook Air M1. Later it becomes a VM on Sol. |
| Moon | **Ariel** | The assistant herself: her personality, conversation and identity |
| Moons | Miranda, Oberon, Puck, Umbriel, Cordelia… | Ariel's components, once they become separate services |

**Why a planet and not a dwarf planet?** The MacBook is a portable device, which would normally make it
a dwarf planet. Here it is dedicated to one permanent role, hosting Ariel, and the name follows the role,
not the hardware. When Uranus moves from the MacBook to a VM on Sol, the name stays and only the
hardware underneath changes. Uranus is an ice giant, and ice giants in Sol's rules are *servers that host
services*.

**Why Ariel is a moon and not the planet:** the planet is the infrastructure and the moon is the service,
as on Jupiter. Ariel is the *identity* that people talk to. Uranus is the machine that holds her.

## Moons of Uranus

| Moon | Role | Why this moon | Status |
|---|---|---|---|
| **Ariel** | The assistant | The spirit of *The Tempest*: airy, playful, mischievous, loyal and quick. The Tinker Bell of Shakespeare. | **chosen** |
| **Miranda** | Memory | The moon Miranda has a patchwork surface, pieced together from fragments, much as a memory is assembled from pieces of a life. | proposed |
| **Oberon** | Reasoning router (local vs cloud) | King of the fairies, who decides who does what. The outermost large moon, the furthest out, as cloud reasoning is. | proposed |
| **Puck** | Initiative and nudges | The messenger who sets things in motion: *"I'll put a girdle round about the earth in forty minutes."* | proposed |
| **Umbriel** | Attention and silence | The darkest moon of Uranus, named after a "dusky, melancholy sprite". The quiet one. | proposed |
| **Cordelia** | Voice (V2) | *"Her voice was ever soft, gentle, and low, an excellent thing in woman."* (*King Lear*) | proposed |

**Free for later:** Titania, Juliet, Portia, Rosalind, Desdemona, Bianca, Cressida, Ophelia,
Belinda, Perdita, Mab, Cupid, Margaret.

## Plain names

As in Sol, moon names are the identity: DNS (`ariel.sol.lan`), dashboard cards (`ARIEL · ASSISTANT`)
and the repo name. Technical identifiers such as container names, data folders and Python packages may
keep plain names (`memory`, `router`) so that logs stay readable.
