"""Colour palettes for the videos (not the window). Captions are checked for contrast: text on bg and
accent_text on accent are at least 4.5:1 (tests/test_studio.py)."""

PALETTES = {
    "aurora": {
        "name": "Aurora", "dark": True,
        "bg": "#0B1026", "bg2": "#1B1446", "blobs": ["#7C3AED", "#EC4899", "#06B6D4"],
        "text": "#FFFFFF", "muted": "#C7D2FE", "accent": "#FACC15", "accent_text": "#1A1300",
        "card": "#FFFFFF14", "card_border": "#FFFFFF2E",
        "badges": ["#8B5CF6", "#EC4899", "#06B6D4", "#F59E0B", "#10B981"],
    },
    "sunset": {
        "name": "Sunset", "dark": True,
        "bg": "#1C0B1F", "bg2": "#3B0F2E", "blobs": ["#F97316", "#DB2777", "#F59E0B"],
        "text": "#FFFFFF", "muted": "#FED7AA", "accent": "#FDE047", "accent_text": "#2A1A00",
        "card": "#FFFFFF14", "card_border": "#FFFFFF2E",
        "badges": ["#F97316", "#DB2777", "#F59E0B", "#E11D48", "#A855F7"],
    },
    "ocean": {
        "name": "Ocean", "dark": True,
        "bg": "#031B34", "bg2": "#06284D", "blobs": ["#0EA5E9", "#14B8A6", "#6366F1"],
        "text": "#FFFFFF", "muted": "#BAE6FD", "accent": "#5EEAD4", "accent_text": "#022C27",
        "card": "#FFFFFF12", "card_border": "#FFFFFF2A",
        "badges": ["#0EA5E9", "#14B8A6", "#6366F1", "#22D3EE", "#3B82F6"],
    },
    "forest": {
        "name": "Forest", "dark": True,
        "bg": "#052016", "bg2": "#0A3323", "blobs": ["#10B981", "#84CC16", "#0D9488"],
        "text": "#FFFFFF", "muted": "#BBF7D0", "accent": "#BEF264", "accent_text": "#1A2E05",
        "card": "#FFFFFF12", "card_border": "#FFFFFF2A",
        "badges": ["#10B981", "#84CC16", "#0D9488", "#22C55E", "#EAB308"],
    },
    "paper": {
        "name": "Paper", "dark": False,
        "bg": "#FFF8EE", "bg2": "#FDEBD3", "blobs": ["#FDBA74", "#F9A8D4", "#A5B4FC"],
        "text": "#1F2937", "muted": "#6B7280", "accent": "#C2410C", "accent_text": "#FFFFFF",
        "card": "#FFFFFFD9", "card_border": "#00000014",
        "badges": ["#EA580C", "#DB2777", "#4F46E5", "#0D9488", "#CA8A04"],
    },
    "candy": {
        "name": "Candy", "dark": False,
        "bg": "#F5F3FF", "bg2": "#FCE7F3", "blobs": ["#C4B5FD", "#F9A8D4", "#99F6E4"],
        "text": "#1E1B4B", "muted": "#5B5B7A", "accent": "#6D28D9", "accent_text": "#FFFFFF",
        "card": "#FFFFFFD9", "card_border": "#1E1B4B14",
        "badges": ["#7C3AED", "#DB2777", "#0D9488", "#EA580C", "#2563EB"],
    },
}

DEFAULT = "aurora"
