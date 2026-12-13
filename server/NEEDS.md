## From L7 (QA), 14:45
- Please restart the server when no live/hero run and no bench render is in flight: agents/critic.py (8 frames + zoom),
  agents/fixer.py (strong controls first) and two small orchestrator edits (attack_for_critic carries "pin"; _call memo key
  includes the agent module VERSION) only take effect after a restart. I could not restart (bench renders through the gate).
- Until then L7 runs heroes headlessly (server.run_headless, renders through the server gate).
