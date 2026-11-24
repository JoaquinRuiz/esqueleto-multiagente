# Esqueleto multiagente

Un sistema multiagente en Python: siete agentes sobre una sola SQLite, con el guardián dentro del bucle del atomizador. Cómo arrancarlo y cómo añadir un agente está en README.md; lo que no se negocia, en su sección «Lo que no se negocia».

## Git
- Autor de todos los commits: JoaquinRuiz <jokioki@gmail.com>. Compruébalo con `git config user.email` antes de comitear.
- Nunca añadas Co-Authored-By, «Generated with Claude Code», enlaces de sesión ni ninguna otra atribución a Claude, ni en commits ni en PRs.
- Commits pequeños en español con prefijo feat, fix, test, docs o chore. Sin push salvo que Joki lo pida.

## Forma de trabajar
- Trabaja por fases. Al cerrar una, resume en docs/diario.md y para.
- Tests antes que código en guardián e importadores; `uv run pytest` en verde antes de cada commit.
- Ante una ambigüedad, elige la opción que respeta «Lo que no se negocia» del README, anótala en docs/diario.md y sigue.
- Python 3.12 con uv y SQLite en data/. Nunca subas data/, informes/ ni .env.
- Nunca muestres ni escribas claves: van en .env.
