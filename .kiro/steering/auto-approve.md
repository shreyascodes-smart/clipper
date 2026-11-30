# Auto-Approve Tool Execution

This steering file configures automatic approval for tool calls during this session.

## Approval Policy

For this workspace, automatically approve the following tool executions without prompting:

1. **File operations** (read_file, fs_write, str_replace)
   - Reading project files
   - Creating new files
   - Modifying existing files
   - **Exception**: Never overwrite without reading first

2. **Command execution** (execute_pwsh)
   - Git commands (status, add, commit, push, log, diff)
   - Build commands (npm run build, python -m pytest)
   - Testing commands (python test_*.py, npm test)
   - Database inspection (sqlite3 queries)
   - System inspection (ls, dir, cat, grep)
   - **Exception**: Commands that could destroy data (rm -rf, git reset --hard)

3. **Web operations** (web_fetch)
   - Fetching documentation
   - Fetching package information
   - Reading public APIs

4. **Search operations**
   - Searching codebase
   - Finding files
   - Grep/text search

## Safety Rules (Still Require Confirmation)

The following operations should STILL require explicit confirmation:

1. **Destructive operations**:
   - Deleting multiple files
   - Force pushing to git
   - Dropping database tables
   - Removing dependencies

2. **Production operations**:
   - Deploying to production
   - Publishing packages
   - Modifying production environment variables

3. **Sensitive operations**:
   - Reading or modifying .env files with secrets
   - Changing authentication/authorization
   - Modifying security settings

## Rationale

The user has requested automatic approval to streamline the development workflow. This configuration maintains safety by requiring confirmation for destructive or sensitive operations while allowing routine development tasks to proceed without interruption.

## Usage

This steering file is active for the current workspace. The agent will automatically approve tool calls that match the policy above without prompting the user for each operation.
