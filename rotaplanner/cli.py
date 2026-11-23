import rotaplanner.database.commands as db_commands

import click


@click.group()
def cli():
    pass


cli.add_command(db_commands.db)
