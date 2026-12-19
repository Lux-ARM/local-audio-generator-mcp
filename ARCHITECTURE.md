# Architecture

## Vue d'ensemble

```
Harness (OpenCode, autre client MCP)
   â”‚  STDIO ou Streamable HTTP (JSON-RPC)
   â–¼
Local Audio Generator MCP (C:\LOCAL_AI\infrastructure\audio-mcp)
   â”œâ”€â”€ server.py      protocole MCP + transports (stdio, http)
   â”œâ”€â”€ tools.py       outils de diagnostic et registre d'outils
   â”œâ”€â”€ adapters.py    construction des commandes des moteurs
   â”œâ”€â”€ models.py      registre dÃ©claratif et vÃ©rification de prÃ©sence
   â”œâ”€â”€ jobs.py        file unique, verrou GPU, persistance, annulation
   â””â”€â”€ config.py      rÃ©solution des chemins (fichier + environnement)
   â”‚
   â”œâ”€â”€ sous-processus env-music â”€â”€â–º ACE-Step (Python ou DiT INT8)
   â”œâ”€â”€ sous-processus env-sfx  â”€â”€â–º Stable Audio Open Small
   â””â”€â”€ serveur externe Earshot (MCP sÃ©parÃ©, non embarquÃ©)
```

## DÃ©cisions

1. **Sans dÃ©pendance** : protocole MCP implÃ©mentÃ© en bibliothÃ¨que standard (sous-ensemble
   initialize / ping / tools / notifications). PortabilitÃ© maximale, aucun environnement Ã  modifier.
2. **Moteurs en sous-processus** : chaque moteur tourne dans son venv d'origine. Aucune fusion
   d'environnements ; les imports spÃ©cifiques (ex. `stable_audio_tools`) sont rÃ©solus dans le
   processus enfant uniquement.
3. **Chemins configurables** : aucun chemin machine dans le code des adaptateurs.
4. **Jobs asynchrones** : un seul job GPU Ã  la fois (verrou mÃ©moire + verrou fichier inter-processus),
   plancher RAM, annulation contrÃ´lÃ©e, journalisation, persistance JSON.
5. **Sorties centralisÃ©es** : `C:\LOCAL_AI\outputs\audio\<job_id>\audio.wav`, consultables via `list_jobs`.
6. **Earshot externe** : c'est dÃ©jÃ  un serveur MCP ; rien de son code n'est copiÃ©.

## Composants internes vs serveurs externes

- **Internes** : noyau MCP, adaptateurs ACE-Step et Stable Audio, registre, gestionnaire de jobs,
  rÃ©solveur de configuration, outils de diagnostic.
- **Externes** : Earshot (serveur MCP sÃ©parÃ©), environnements Python des moteurs, binaires ACE-Step GGUF.

## Transports

| | STDIO | Streamable HTTP |
|---|---|---|
| Usage | local, un client | serveur partagÃ© multi-clients |
| ImplÃ©mentÃ© | oui | oui (mode sans Ã©tat, rÃ©ponses JSON ; pas de SSE serveur) |
| GET / DELETE | - | 405 explicite |

## Limites connues

- Pas de notifications serveurâ†’client ni de progression en streaming.
- La VRAM/RAM de la machine (16 Go) impose une stricte sÃ©rialisation des gÃ©nÃ©rations.
- ACE-Step GGUF (acestep.cpp) n'est pas encore exposÃ© par un adaptateur.
