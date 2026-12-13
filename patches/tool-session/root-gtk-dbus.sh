#!/bin/bash
# Session-service diagnostics go to this root-only log; app stderr stays visible.
umask 077
exec /usr/bin/dbus-daemon --syslog-only "$@" 2>>/var/log/cezanne-tool-session.log
