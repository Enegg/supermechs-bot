import logging
from functools import partial

from discord import ComponentLimits, markdown as md, text_to_file
from discord.message_builder import MessageBuilder
from disnake import Event, InteractionTimedOut
from disnake.ext import commands

from app import i18n, ui
from app.assets import Colors
from app.core.config import CONFIG
from app.core.state import State
from app.typeshed import CommandInteraction
from app.utils import format_exception

_LOG = logging.getLogger("event.command_error")


def get_user_error_message(
    inter: CommandInteraction, exc: commands.CommandError, state: State
) -> str | None:
    gettext = i18n.get_gettext(inter, state)

    match exc:
        case commands.NotOwner():
            info = gettext("command-dev")

        case commands.UserInputError() | commands.CheckFailure():
            # TODO: localize (some UserInputErrors are localized)
            info = str(exc)

        case commands.MaxConcurrencyReached():
            # TODO: localize
            info = str(exc)

        case commands.CommandInvokeError(original=TimeoutError()):
            _LOG.warning("Command %s timed out", inter.application_command.qualified_name)
            info = gettext("command-timeout")

        case _:
            info = None

    return info


def exception_to_message(exc: BaseException, inter: CommandInteraction, /) -> MessageBuilder:
    arguments = ", ".join(f"`{option}: {value}`" for option, value in inter.filled_options.items())
    container, add_component = ui.container(accent_color=Colors.error)
    title_lines = [
        "## ⚠️ Uncaught exception",
        f"Place: {md.channel_mention(inter.channel_id)}",
        f"User: {inter.author.mention} (`{inter.author.display_name}`)",
        f"Command: {md.command_mention(inter.data)} {arguments}",
    ]

    traceback_text = format_exception(exc)
    builder = MessageBuilder()

    if md.codeblock_size(traceback_text) <= ComponentLimits.text_display_content:
        add_component(ui.TextDisplay("\n".join(title_lines)))
        add_component(ui.TextDisplay(md.codeblock(traceback_text)))

    else:
        title_lines.append(f"Exception: `{type(exc).__name__}: {exc}`")
        add_component(ui.TextDisplay("\n".join(title_lines)))
        file = text_to_file(traceback_text, "traceback.py")
        builder.add_files(file)
        add_component(ui.file(file))

    return builder.with_components(container)


async def on_slash_command_error(
    inter: CommandInteraction, exc: commands.CommandError, state: State
) -> None:
    if (msg := get_user_error_message(inter, exc, state)) is not None:
        try:
            await inter.send(msg, ephemeral=True)
        except InteractionTimedOut:
            pass
        return

    error = exc.original if isinstance(exc, commands.CommandInvokeError) else exc
    _LOG.error("Exception in %s", inter.application_command.qualified_name, exc_info=error)
    builder = exception_to_message(error, inter)
    await send_response(inter, builder, state)


if CONFIG.indev:

    async def send_response(
        inter: CommandInteraction, builder: MessageBuilder, state: State
    ) -> None:
        params = builder.get_send_params()
        try:
            await inter.send(**params)

        except InteractionTimedOut:
            if state.logs_channel is not None:
                await state.logs_channel.send(**params)

else:

    async def send_response(
        inter: CommandInteraction, builder: MessageBuilder, state: State
    ) -> None:
        if state.logs_channel is not None:
            await state.logs_channel.send(**builder.get_send_params())

        try:
            await inter.send(
                i18n.get_message(state.i18n, inter.locale, "command-error"), ephemeral=True
            )

        except InteractionTimedOut:
            pass


def setup(state: State, /) -> None:
    state.bot.add_listener(partial(on_slash_command_error, state=state), Event.slash_command_error)
