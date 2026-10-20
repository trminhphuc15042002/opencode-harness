import { mkdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { homedir } from 'node:os';

const CHECKPOINT_DIR = join(homedir(), '.config', 'opencode', 'checkpoints');

function ensureDir() {
  if (!existsSync(CHECKPOINT_DIR)) {
    mkdirSync(CHECKPOINT_DIR, { recursive: true });
  }
}

export const CheckpointPlugin = async ({ project, client, $, directory, worktree }) => {
  ensureDir();

  return {
    "experimental.session.compacting": async (input, output) => {
      output.context.push(`## Active Session State
When compacting this session, PRESERVE:
1. Current task and its completion status
2. Files being actively modified (full paths)
3. Key architectural decisions made this session
4. Next immediate steps and any blockers
DISCARD: verbose tool outputs, repeated file reads, debug traces, failed attempts.`);
    },
  };
};
