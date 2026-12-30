#!/bin/bash
set -euo pipefail
: "${LAB_PASSWORD:?ephemeral lab password required}"
echo "lab:$LAB_PASSWORD" | chpasswd
unset LAB_PASSWORD
ssh-keygen -A
cat > /etc/ssh/sshd_config <<'EOF'
Port 22
UsePAM yes
PasswordAuthentication yes
PubkeyAuthentication yes
PermitRootLogin no
LogLevel VERBOSE
Subsystem sftp /usr/lib/openssh/sftp-server
EOF
cat > /var/ossec/etc/ossec.conf <<EOF
<ossec_config>
  <client>
    <server><address>phase2-manager</address><port>1514</port><protocol>tcp</protocol></server>
    <enrollment><enabled>yes</enabled><manager_address>phase2-manager</manager_address><agent_name>${HOSTNAME}</agent_name></enrollment>
  </client>
  <localfile><log_format>syslog</log_format><location>/var/log/auth.log</location></localfile>
</ossec_config>
EOF
rsyslogd
/var/ossec/bin/wazuh-control start
exec /usr/sbin/sshd -D
