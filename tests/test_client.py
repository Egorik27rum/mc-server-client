import subprocess
import sys
import unittest
from unittest.mock import patch

from client import send_action, ssh_args
from mc_client.ssh import SshSession


class ClientTest(unittest.TestCase):
    def test_command_is_passed_through_stdin_with_one_lf(self):
        command = 'say "hi"; $(echo test) & ♫'
        program = (
            "import sys; data = sys.stdin.buffer.read(); "
            "assert data.endswith(b'\\n') and not data.endswith(b'\\r\\n'); "
            "sys.stdout.buffer.write(data)"
        )
        with patch("mc_client.ssh.ssh_args", return_value=[sys.executable, "-c", program]) as args:
            self.assertEqual(send_action("mc-termux", "command", command), command)
        args.assert_called_once_with("mc-termux", "command")

    def test_remote_command_is_constant(self):
        self.assertEqual(
            ssh_args("mc-termux", "command")[-2:],
            ["mc-termux", 'bash "$HOME/mc-server/serverctl.sh" command'],
        )

    def test_closed_session_cannot_launch_ssh(self):
        session = SshSession("mc-termux")
        session.close()
        with patch.object(subprocess, "Popen") as process, self.assertRaises(RuntimeError):
            session.send("status")
        process.assert_not_called()

    def test_invalid_inputs(self):
        for host in ("", "-oProxyCommand=foo", "two words"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                ssh_args(host, "status")
        for command in ("", "  ", "list\nstop", "say \x1b"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                send_action("mc-termux", "command", command)
