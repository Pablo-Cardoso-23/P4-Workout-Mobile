from dataclasses import dataclass

import flet as ft


@dataclass(frozen=True)
class AppPalette:
    bg: str
    card: str
    surface: str
    border: str
    text: str
    text_muted: str
    primary: str
    primary_surface: str
    primary_border: str
    accent: str
    success: str
    warning: str
    danger: str
    card_shadow: str
    is_dark: bool = True
    on_primary: str = "#FFFFFF"


DARK_PALETTE = AppPalette(
    bg="#0F0F0F",
    card="#1A1A1A",
    surface="#141414",
    border="#2A2A2A",
    text="#FFFFFF",
    text_muted="#9CA3AF",
    primary="#007BFF",
    primary_surface="#1A007BFF",
    primary_border="#4D007BFF",
    accent="#00E5FF",
    success="#22C55E",
    warning="#F59E0B",
    danger="#EF4444",
    card_shadow="#00000000",
    is_dark=True,
    on_primary="#FFFFFF",
)

LIGHT_PALETTE = AppPalette(
    bg="#F4F6F9",
    card="#FFFFFF",
    surface="#EEF2F6",
    border="#CBD5E1",
    text="#0F172A",
    text_muted="#475569",
    primary="#0066D6",
    primary_surface="#1A007BFF",
    primary_border="#66007BFF",
    accent="#0284C7",
    success="#16A34A",
    warning="#D97706",
    danger="#DC2626",
    card_shadow="#140F172A",
    is_dark=False,
    on_primary="#FFFFFF",
)


def resolve_theme_mode(valor: str) -> ft.ThemeMode:
    """Converte a string salva ('system', 'dark', 'light') para ft.ThemeMode."""
    v = (valor or "system").strip().lower()
    if v == "dark":
        return ft.ThemeMode.DARK
    if v == "light":
        return ft.ThemeMode.LIGHT
    return ft.ThemeMode.SYSTEM


def is_dark_mode(page: ft.Page) -> bool:
    """Determina se o tema efetivo atual e escuro considerando theme_mode e platform_brightness."""
    mode = getattr(page, "theme_mode", ft.ThemeMode.SYSTEM)
    if mode == ft.ThemeMode.LIGHT:
        return False
    if mode == ft.ThemeMode.DARK:
        return True
    brightness = getattr(page, "platform_brightness", None)
    if brightness == ft.Brightness.LIGHT:
        return False
    return True


def get_palette(page: ft.Page) -> AppPalette:
    """Retorna a paleta ativa (clara ou escura) de acordo com o estado da pagina."""
    return DARK_PALETTE if is_dark_mode(page) else LIGHT_PALETTE


def build_card_shadow(palette: AppPalette) -> ft.BoxShadow | None:
    """Retorna sombra sutil nos cards no modo claro para profundidade sobre o fundo."""
    if not palette.is_dark:
        return ft.BoxShadow(
            color=palette.card_shadow,
            blur_radius=12,
            offset=ft.Offset(0, 4),
        )
    return None


def build_input_border(
    palette: AppPalette, radius: float = 8.0
) -> dict[ft.ControlState, ft.InputBorder]:
    """Cria bordas modernas Flet 1.x adaptadas a paleta ativa."""
    return {
        ft.ControlState.DEFAULT: ft.OutlineInputBorder(
            side=ft.BorderSide(width=1, color=palette.border),
            border_radius=radius,
        ),
        ft.ControlState.FOCUSED: ft.OutlineInputBorder(
            side=ft.BorderSide(width=2, color=palette.primary),
            border_radius=radius,
        ),
    }


def build_logo_p4(palette: AppPalette, size: int = 26) -> ft.Text:
    """Retorna o componente oficial da logo P4 WORKOUT reativa ao tema."""
    return ft.Text(
        size=size,
        weight=ft.FontWeight.W_900,
        spans=[
            ft.TextSpan(
                "P",
                ft.TextStyle(color=palette.text, weight=ft.FontWeight.W_900),
            ),
            ft.TextSpan(
                "4",
                ft.TextStyle(color=palette.primary, weight=ft.FontWeight.W_900),
            ),
            ft.TextSpan(
                " WORKOUT",
                ft.TextStyle(color=palette.text, weight=ft.FontWeight.W_900),
            ),
        ],
    )
