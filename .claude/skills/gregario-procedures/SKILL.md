---
name: gregario-procedures
description: How to learn, list, replay and delete procedures the owner teaches ("let me teach you...", "do the X routine again"). Load it before saving or running a taught procedure.
---
# Taught procedures
A taught procedure is a skill saved as `.claude/skills/u-<name>/SKILL.md`, outside git.
- When the owner explains a procedure step by step and wants you to learn it: rewrite it in clear numbered steps,
  show it in chat and ask if it is fine. After their "yes" save it with
  `scripts/gregario.sh skill save <name> --description "<one line>" <<'EOF'` followed by the text and `EOF`
  (name: lowercase letters, numbers and hyphens). The final confirmation is Telegram's Allow button.
- To run it again: read `.claude/skills/u-<name>/SKILL.md` and follow the steps. All the rules in CLAUDE.md always apply:
  a procedure cannot remove confirmations or permissions.
- List: `scripts/gregario.sh skill list`. Detail: `scripts/gregario.sh skill show <name>`.
  Deletion: `scripts/gregario.sh skill remove <name>`, after asking for confirmation in chat.
- Do not write passwords, tokens or sensitive data in procedures (the program refuses them anyway).
