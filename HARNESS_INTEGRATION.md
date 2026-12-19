# IntÃ©gration dans un harness

Le serveur ne dÃ©pend d'aucun harness : tout client MCP compatible peut le lancer ou s'y connecter.
Un seul exemplaire du code et des modÃ¨les est utilisÃ© - ne crÃ©ez jamais de copie par harness.

## OpenCode (STDIO)

Ajouter dans `opencode.jsonc` (section `mcp.servers`) :

```jsonc
"local-audio": {
  "type": "local",
  "command": ["python", "C:\\LOCAL_AI\\infrastructure\\audio-mcp\\scripts\\run_server.py"],
  "environment": {},
  "disabled": false
}
```

## OpenCode (Streamable HTTP)

DÃ©marrer le serveur une fois (`python scripts\run_server.py --transport http --port 8765`),
puis dÃ©clarer :

```jsonc
"local-audio": { "type": "remote", "url": "http://127.0.0.1:8765/mcp" }
```

## Autre client MCP

- STDIO : lancer `python scripts\run_server.py` et parler JSON-RPC sur stdin/stdout (UTF-8).
- HTTP : `POST http://127.0.0.1:8765/mcp` avec `Content-Type: application/json`
  (mode sans Ã©tat : pas de session, pas de notifications serveur, GET renvoie 405).

## Earshot reste sÃ©parÃ©

Earshot est son propre serveur MCP (`python -m earshot mcp`). DÃ©clarez-le dans chaque harness qui
en a besoin ; ne le fusionnez pas dans Local Audio Generator MCP et ne copiez pas son installation.

## Recommandation

- STDIO par dÃ©faut (simple, local, un processus par client).
- HTTP quand plusieurs harness doivent partager la mÃªme file de jobs et l'Ã©tat des productions.
