"""Local data for the Figma previews. No files are read or written."""

PROPERTIES = """# Minecraft server properties

motd=Vladivostok Survival
server-port=25565
max-players=12
view-distance=8
simulation-distance=6
difficulty=normal
gamemode=survival
online-mode=true
white-list=false
enable-command-block=false
spawn-protection=16
level-name=world
"""

LOG = (
    ("16:42:11", "SSH", "Подключено к серверу"),
    ("16:42:12", "INFO", "Загружен мир «world»"),
    ("16:42:12", "INFO", 'Done (3.821s)! For help, type "help"'),
    ("16:43:09", "CMD", "> list"),
    ("16:43:09", "INFO", "There are 2 of a max of 12 players online: Alex, Steve"),
)

FILES = {
    "server.properties": PROPERTIES,
    "eula.txt": "eula=true\n",
    "ops.json": "[]\n",
    "whitelist.json": "[]\n",
    "config/paper-global.yml": "# Paper global configuration\n_version: 29\n",
    "logs/latest.log": "\n".join(f"{time}  {level:4}  {line}" for time, level, line in LOG) + "\n",
}

DIRECTORIES = ("config", "logs", "plugins", "world")
