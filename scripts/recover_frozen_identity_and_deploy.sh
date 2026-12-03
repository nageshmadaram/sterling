#!/usr/bin/env bash
# Retired one-off November 12 recovery/deployment runner.
# Original immutable historical source:
# 7e9a61c1defd61d8e9ab2373fa7dea3daa5a4b72:scripts/recover_frozen_identity_and_deploy.sh
# This historical command was tied to a failed backup and obsolete SHA pair.
# It must never perform automatic duplicate backup/restore during routine work.
set -Eeuo pipefail
printf '%s\n' 'BLOCKED: retired one-off recovery deployment runner.' \
  'Use scripts/sterling_release.py for compatible presentation releases.' \
  'Coordinated backend releases require an explicitly reviewed maintenance profile.' \
  'See docs/operations/ROUTINE_DEPLOYMENT_RECOVERY.md.' \
  'Explicit recovery and certification commands remain available; no state changed.' >&2
exit 2
