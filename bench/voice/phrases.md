# Listening test: phrases

Read these out loud in **one recording**, in order, with a short pause (about 2 s) between phrases. Use your
normal voice and normal speed, the way you'd talk to Ariel. Then talk freely for about 30 seconds about your
day, mixing languages as you usually do.

- **Recording:** iPhone Voice Memos or anything else. Any format (m4a, mp3, wav).
- **Where to put it:** on Earth, in `C:\Users\boris\Documents\ariel-voice-test\`.

Each speech-to-text candidate (local Whisper large-v3-turbo, local Parakeet v3, cloud ElevenLabs Scribe)
transcribes the same file. The lines below are the reference: the score is the word error rate per phrase,
plus the speed. The free part has no reference and is judged by reading it.

1. Hey Ariel, tu peux me rappeler ce qu'on a dit hier sur le projet Vega ?
2. Ik heb morgen om half negen een meeting, dus wake me up at seven thirty.
3. Honestly, je suis crevé, the whole day was just meetings and more meetings.
4. Kun je even checken of Jupiter nog draait? Proxmox deed raar vanmorgen.
5. On part en week-end le vingt-sept décembre, et on rentre le trente.
6. Wat denk jij, moet ik die laptop van vijftienhonderd euro kopen of niet?
7. Remind me: the backup disk on Sol, il faut le remplacer avant la fin du mois.
8. Bon, laat maar, on en reparle demain, okay?
9. Ariel, stop. Nouvelle conversation.
10. Ik zit vast met die Docker container, the logs say permission denied.
11. Est-ce que tu peux m'expliquer simplement ce que fait Nginx Proxy Manager ?
12. The birthday is on the fourteenth of March, vergeet het niet.
13. C'est quoi le plan pour ce week-end, tu as une idée ?
14. Ugh, I lost my keys again. Waar heb ik ze gelegd, denk je?
15. Think carefully: est-ce que je devrais accepter cette offre d'emploi ?

What the set covers: switching language mid-sentence (2, 3, 7, 8, 10, 12, 14, 15), the system's own names
(Ariel, Vega, Jupiter, Proxmox, Sol, Docker, Nginx), numbers, dates and times in each language (2, 5, 6,
12), short commands (9), and Dutch and French sounds that trip up recognisers (g/ch, ui, liaisons).
