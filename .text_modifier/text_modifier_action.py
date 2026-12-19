import sys
import pyperclip
from PIL import Image
from _key2key import auto_convert
from _translator import translate
from _calculator import calculate
from _qr_coder import generate_qr_code
from _helper import get_help



actions = {
    "translate": translate,
    "key2key": auto_convert,
    "calculate": calculate,
    "qr_code": generate_qr_code,
    "help": get_help,
}


def modify_text(text: str, args) -> str:
    result = actions[args[1]](text, *args[2:])
    return result


def send_to_clipboard_text(text: str):
    """Copy text to clipboard (cross-platform)."""
    pyperclip.copy(text)


def send_to_clipboard_image(img: Image.Image):
    import platform
    import io

    """Copy image to clipboard (platform-specific)."""
    system = platform.system()

    if system == "Windows":
        import win32clipboard

        # Convert image to DIB (BMP without header)
        output = io.BytesIO()
        img.convert("RGB").save(output, "BMP")
        data = output.getvalue()[14:]  # remove 14-byte BMP header
        output.close()

        win32clipboard.OpenClipboard()
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
        win32clipboard.CloseClipboard()

        # elif system == "Darwin":  # macOS
        #     import subprocess

        #     # macOS: use "pngpaste" or "osascript"
        #     output = io.BytesIO()
        #     img.save(output, format="PNG")
        #     process = subprocess.Popen(
        #         [
        #             "osascript",
        #             "-e",
        #             'set the clipboard to (read (POSIX file "/dev/stdin") as JPEG picture)',
        #         ],
        #         stdin=subprocess.PIPE,
        #     )
        #     process.communicate(output.getvalue())
        #     output.close()

        # elif system == "Linux":
        # import subprocess

        # # Linux: requires xclip or xsel installed
        # output = io.BytesIO()
        # img.save(output, format="PNG")
        # p = subprocess.Popen(
        #     ["xclip", "-selection", "clipboard", "-t", "image/png"],
        #     stdin=subprocess.PIPE,
        # )
        # p.communicate(output.getvalue())
        # output.close()
    else:
        raise NotImplementedError(f"Clipboard image not supported on {system}")


def send_to_clipboard(data):
    if "qrcode.image.pil.PilImage" in str(type(data)):
        send_to_clipboard_image(data)
    else:
        send_to_clipboard_text(data)


if len(sys.argv) > 1:
	text = 'Error: No Text to Modify'

	try:
    	text = pyperclip.paste()
	except:
		text = 'Error: No Text to Modify'

	try:
    	result = modify_text(text, sys.argv)
	except:
    	result = f'Error: Cannot Modify The Text {text}'
	send_to_clipboard(result)
	
