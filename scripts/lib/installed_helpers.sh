# Copyright (c) 2026 The WAM Coin developers
# Distributed under the MIT software license, see COPYING.
#
# ===========================================================================
#  installed_helpers.sh -- the programs of deploy/ that run from a copy
# ===========================================================================
#
#  systemd, certbot, sshd and a person at the keyboard start these from
#  /usr/local/bin, not from the checkout, so a new version reaches a host only
#  when it is copied there. This is the one list of them, by their path under
#  deploy/. deploy.sh refreshes what is on it and check_installed_helpers.sh
#  compares it. They had a list each, and the three that handle certificates
#  were on neither. scripts/test/test_installed_helpers.sh looks for one that
#  is missing.
# ===========================================================================

INSTALLED_HELPERS="wam-backup.sh test-backup-pass.sh wam-concentration-log.sh cert/wam-accept-cert cert/wam-send-cert cert/wam-reload-electrumx cert/wam-reload-nginx"
