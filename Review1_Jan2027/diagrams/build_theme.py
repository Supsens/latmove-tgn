"""One set of theme colours and fonts for the deck and the diagram file."""
import re
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

COLORS = dict(dk1="1F2A44", lt1="FFFFFF", dk2="12285A", lt2="F4F6FC", accent1="5B3FA8", accent2="1B4B91", accent3="B86E00",
              accent4="2C7FD0", accent5="D98A00", accent6="55607A", hlink="1B4B91", folHlink="5B3FA8")


def set_theme(prs, font="Calibri"):
    part = prs.slide_masters[0].part.part_related_by(RT.THEME)
    x = part._blob.decode("utf8")
    for k, v in COLORS.items():
        x = re.sub(rf"<a:{k}>.*?</a:{k}>", f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>', x, flags=re.S)
    x = re.sub(r'(<a:(?:major|minor)Font>\s*<a:latin typeface=")[^"]*', rf"\g<1>{font}", x)
    x = re.sub(r'(<a:theme [^>]*name=")[^"]*', r"\g<1>TRAIL Review", x)
    part._blob = x.encode("utf8")
