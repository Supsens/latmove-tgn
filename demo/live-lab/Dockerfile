FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -qq && apt-get install -y -qq openssh-server openssh-client rsyslog curl sshpass \
    && curl -fsSL https://packages.wazuh.com/4.x/apt/pool/main/w/wazuh-agent/wazuh-agent_4.9.2-1_amd64.deb -o /tmp/agent.deb \
    && dpkg -i /tmp/agent.deb && rm /tmp/agent.deb \
    && useradd --create-home --shell /bin/bash lab \
    && mkdir -p /run/sshd /home/lab/.ssh && chmod 700 /home/lab/.ssh \
    && chown -R lab:lab /home/lab/.ssh && touch /var/log/auth.log
COPY endpoint-entrypoint.sh /usr/local/bin/endpoint-entrypoint
COPY endpoint-rsyslog.conf /etc/rsyslog.conf
RUN chmod +x /usr/local/bin/endpoint-entrypoint
ENTRYPOINT ["/usr/local/bin/endpoint-entrypoint"]
