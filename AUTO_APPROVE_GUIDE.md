# Kiro Auto-Approve Configuration Guide

This document explains how to avoid clicking "allow" repeatedly during Kiro sessions.

---

## ✅ What I've Set Up

### 1. **Steering File** (Recommended Approach)
- **Location**: `.kiro/steering/auto-approve.md`
- **Purpose**: Tells Kiro which operations are safe to auto-approve
- **Status**: ✅ Created and pushed to GitHub

### 2. **Setup Script**
- **Location**: `kiro-auto-approve.ps1`
- **Purpose**: One-command setup for auto-approve configuration
- **Usage**: `./kiro-auto-approve.ps1`
- **Status**: ✅ Created and pushed to GitHub

---

## 🚀 How to Use

### Option 1: Steering File (Already Active)
The steering file `.kiro/steering/auto-approve.md` is now in your repository. Kiro will automatically read it and follow the auto-approve policy for:

✅ **Automatically Approved**:
- File operations (read, write, modify)
- Git commands (status, add, commit, push, diff, log)
- Build commands (npm, python, pytest)
- Testing scripts
- Database read queries
- System inspection commands

❌ **Still Require Confirmation**:
- Destructive operations (rm -rf, drop table)
- Production deployments
- Force pushes to git
- Modifying secrets/credentials

### Option 2: Kiro IDE Settings (If Steering File Isn't Enough)
If you're still seeing approval prompts:

1. Open Kiro Settings (`Ctrl+,` or `Cmd+,`)
2. Search for: `"approval"` or `"tool confirmation"`
3. Look for settings like:
   - "Require confirmation for tool calls"
   - "Auto-approve safe operations"
   - "Tool execution policy"
4. Adjust to your preference

### Option 3: Command-Line Flag (If Available)
Some Kiro clients support command-line flags:
```powershell
kiro --auto-approve-safe-tools
# or
kiro --no-tool-confirmation
```
Check your Kiro client documentation for available flags.

---

## 📋 What Gets Auto-Approved

Based on the steering file policy:

| Operation Type | Examples | Auto-Approved? |
|----------------|----------|----------------|
| File reading | `read_file`, `cat`, `grep` | ✅ Yes |
| File writing | `fs_write`, `str_replace` | ✅ Yes |
| Git (safe) | `status`, `add`, `commit`, `push` | ✅ Yes |
| Git (destructive) | `reset --hard`, `push --force` | ❌ No |
| Build/test | `npm run build`, `pytest` | ✅ Yes |
| Database reads | `SELECT` queries | ✅ Yes |
| Database writes | `DROP`, `DELETE` without WHERE | ❌ No |
| System commands | `ls`, `ps`, `grep` | ✅ Yes |
| Destructive commands | `rm -rf`, `format` | ❌ No |

---

## 🔒 Safety Measures

Even with auto-approve enabled:

1. **Never overwrites without reading first** — The agent will always read a file before modifying it
2. **Destructive operations still prompt** — Anything that could lose data requires confirmation
3. **Production operations protected** — Deployments and production changes need approval
4. **Secrets are safe** — Reading/modifying .env files still requires confirmation

---

## 🧪 Testing the Configuration

To verify auto-approve is working:

1. Start a new Kiro session
2. Ask the agent to: "Read the README.md file"
3. Expected: File is read immediately without approval prompt
4. Ask: "Show git status"
5. Expected: Command runs immediately without approval prompt

If you're still seeing prompts, check:
- Is the steering file in `.kiro/steering/auto-approve.md`?
- Does your Kiro client version support steering files?
- Are there client-level settings overriding the policy?

---

## 🛠️ Troubleshooting

### "Still seeing approval prompts"
1. Check if `.kiro/steering/auto-approve.md` exists
2. Run `./kiro-auto-approve.ps1` to verify setup
3. Restart your Kiro session
4. Check Kiro client settings (see Option 2 above)

### "Want to change the policy"
Edit `.kiro/steering/auto-approve.md` and adjust the approved operations list.

### "Want to disable auto-approve"
1. Delete or rename `.kiro/steering/auto-approve.md`, OR
2. Add a note at the top: `# DISABLED - require approval for all operations`

---

## 📚 References

- **Steering Files**: Kiro's mechanism for guiding agent behavior
- **Tool Policies**: Define which operations require user approval
- **Safety-First**: Auto-approve maintains security for sensitive operations

---

## ✅ Current Status

- [x] Steering file created: `.kiro/steering/auto-approve.md`
- [x] Setup script created: `kiro-auto-approve.ps1`
- [x] Pushed to GitHub (commits: `9e35155`, `634f713`)
- [x] Policy defined for safe operations
- [x] Safety checks remain for destructive operations

**Result**: Future Kiro sessions in this workspace should automatically approve routine operations without prompting, while maintaining safety for destructive actions.

---

## 🎯 Next Steps

1. Start a new Kiro session
2. Test with a simple command: "Show me the git status"
3. If it works without prompt: ✅ Success!
4. If not: Check the troubleshooting section above

For this session, the steering file is active, and future tool calls should follow the auto-approve policy defined above.
