package mcclient.completion;

import com.google.gson.Gson;
import com.mojang.brigadier.arguments.StringArgumentType;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Base64;
import net.minecraft.commands.Commands;
import net.minecraft.commands.CommandSourceStack;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.RegisterCommandsEvent;

@Mod("mcclient_completion")
public final class ConsoleCompletion {
    private static final Gson JSON = new Gson();

    public ConsoleCompletion() {
        NeoForge.EVENT_BUS.addListener(this::register);
    }

    private void register(RegisterCommandsEvent event) {
        var dispatcher = event.getDispatcher();
        dispatcher.register(Commands.literal("mcclient_complete")
            .requires(source -> source.hasPermission(4) && source.getEntity() == null)
            .then(Commands.argument("id", StringArgumentType.word())
                .then(Commands.argument("prefix", StringArgumentType.word()).executes(context -> {
                    String id = StringArgumentType.getString(context, "id");
                    String encoded = StringArgumentType.getString(context, "prefix");
                    if (!id.matches("[a-f0-9]{32}") || !encoded.matches("[A-Za-z0-9_-]{1,8192}")) {
                        return 0;
                    }
                    Path directory = Path.of(".mcclient-suggestions");
                    if (!Files.isRegularFile(directory.resolve(id + ".request"))) {
                        return 0;
                    }
                    String prefix = new String(Base64.getUrlDecoder().decode(encoded), StandardCharsets.UTF_8);
                    CommandSourceStack source = context.getSource();
                    dispatcher.getCompletionSuggestions(dispatcher.parse(prefix, source))
                        .whenComplete((result, error) -> {
                            if (error == null) {
                                var entries = result.getList().stream()
                                    .filter(item -> !item.getText().equals("mcclient_complete"))
                                    .map(item -> new Match(item.getRange().getStart(),
                                        item.getRange().getEnd(), item.getText()))
                                    .toList();
                                writeResponse(directory, id, entries);
                            }
                        });
                    return 1;
                }))));
    }

    private record Match(int start, int end, String text) {}

    private static void writeResponse(Path directory, String id, Object entries) {
        Path pending = directory.resolve(id + ".tmp");
        try {
            if (!Files.isRegularFile(directory.resolve(id + ".request"))) {
                return;
            }
            Files.writeString(pending, JSON.toJson(entries));
            Files.move(pending, directory.resolve(id), StandardCopyOption.ATOMIC_MOVE);
        } catch (IOException error) {
            throw new java.io.UncheckedIOException(error);
        }
    }
}
