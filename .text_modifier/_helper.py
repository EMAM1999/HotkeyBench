def get_help(text: str):
    #     return """
    # ## Shortcuts
    # **(Copy or Just Select the text then press the shortcut)**

    # | Shortcut | Description |
    # |---|---|
    # | Ctrl + Alt + M | Convert from English to Arabic <i>-key to key-</i> and vice versa |
    # | Ctrl + Alt + T | Translate from English to Arabic and vice versa <i>-based on the system language-</i> |
    # | Ctrl + Alt + C | Calculate mathematical equations |
    # | Ctrl + Alt + Q | Generate QR-code image from text|
    # | Ctrl + Alt + H | Close the device <i>-<u>Hibernate</u>-</i> |
    # | Ctrl + Alt + p | Ask for help |
    # """
    lines = []
    with open(".text_modifier/README.md", "r") as f:
        for line in f:
            if "Shortcuts" in line:
                read = True
            elif line[0] == "#":
                read = False
            if read:
                lines.append(line)
    return "\n".join(lines)
