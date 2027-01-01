# Where the parts come from
- Font Figtree: SIL Open Font License 1.1, text in fonts/OFL.txt. Source: github.com/google/fonts/tree/main/ofl/figtree
- logo.png: the wordmark from bellabona.com, belongs to Bella&Bona. Not shown in the ads, kept so it can be swapped in.
- pictures/: made with OpenAI gpt-image-2.6-flare, prompts in ../pictures.yaml, cost per picture in pictures/made.json.
- Voice (not in git, in data/creative/voices): Piper voice de_DE-thorsten_emotional-medium. Its model card says: recordings CC0
  (github.com/thorstenMueller/Thorsten-Voice), fine-tuned from the CC0 "rdh" base. We do not use the "high" Thorsten voice or the
  "kerstin" voices, because they were fine-tuned from other English voices with their own licences.
- Piper itself (piper-tts) is GPL-3.0. We only run it as a tool; nothing of it is inside the ads.
- Noises (hum, ding, door, paper): calculated in sound.py.
