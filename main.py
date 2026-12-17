import asyncio
from typing import Any

import flet as ft

from core.seed import init_db
from core.theme import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    get_palette,
    resolve_theme_mode,
)
from models.config_models import get_config, set_config
from views.cardio_view import build_cardio_view
from views.nutrition_view import build_nutrition_view
from views.routines_view import build_routines_view
from views.stats_view import build_stats_view
from views.train_view import build_train_view


def main(page: ft.Page) -> None:
    init_db()

    modo_tema_salvo = get_config("theme_mode", "system")
    page.title = "P4 Workout"
    page.window.width = 400
    page.window.height = 820
    page.theme_mode = resolve_theme_mode(modo_tema_salvo)
    page.padding = 0

    page.theme = ft.Theme(
        color_scheme_seed=LIGHT_PALETTE.primary,
        scaffold_bgcolor=LIGHT_PALETTE.bg,
        scrollbar_theme=ft.ScrollbarTheme(thickness=0.0, radius=0),
    )
    page.dark_theme = ft.Theme(
        color_scheme_seed=DARK_PALETTE.primary,
        scaffold_bgcolor=DARK_PALETTE.bg,
        scrollbar_theme=ft.ScrollbarTheme(thickness=0.0, radius=0),
    )

    paleta_inicial = get_palette(page)
    page.bgcolor = paleta_inicial.bg

    aba_atual: int = 0
    intro_concluida: bool = False
    render_seq: int = 0

    switcher_abas = ft.AnimatedSwitcher(
        content=ft.Container(expand=True),
        expand=True,
        transition=ft.AnimatedSwitcherTransition.FADE,
        duration=250,
        reverse_duration=150,
        switch_in_curve=ft.AnimationCurve.EASE_OUT,
        switch_out_curve=ft.AnimationCurve.EASE_IN,
    )

    def _construir_view_aba(indice: int) -> ft.Control:
        if indice == 0:
            return build_train_view(page)
        if indice == 1:
            return build_cardio_view(page)
        if indice == 2:
            return build_routines_view(page)
        if indice == 3:
            return build_stats_view(page)
        return build_nutrition_view(page)

    def _montar_aba(indice: int) -> None:
        nonlocal aba_atual, render_seq
        aba_atual = indice
        render_seq += 1
        switcher_abas.content = ft.Container(
            key=f"tab_{indice}_{render_seq}",
            expand=True,
            content=_construir_view_aba(indice),
        )

    btn_config_tema = ft.IconButton(
        icon=ft.Icons.SETTINGS_OUTLINED,
        icon_color=paleta_inicial.text_muted,
        icon_size=20,
        width=36,
        height=36,
        tooltip="Aparência",
    )

    txt_status_tema = ft.Text(
        "P4 WORKOUT",
        size=11,
        weight=ft.FontWeight.BOLD,
        color=paleta_inicial.text_muted,
        style=ft.TextStyle(letter_spacing=2, color=paleta_inicial.text_muted),
    )

    barra_topo_config = ft.Container(
        padding=ft.Padding.only(left=16, right=10, top=6, bottom=0),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                txt_status_tema,
                btn_config_tema,
            ],
        ),
    )

    conteudo_principal = ft.Container(
        expand=True,
        bgcolor=paleta_inicial.bg,
        opacity=1.0,
        animate_opacity=ft.Animation(250, ft.AnimationCurve.EASE_OUT),
        content=ft.Column(
            expand=True,
            spacing=0,
            controls=[
                barra_topo_config,
                ft.Container(
                    expand=True,
                    padding=ft.Padding.only(left=16, right=16, top=6, bottom=16),
                    content=switcher_abas,
                ),
            ],
        ),
    )

    def ao_trocar_aba(evento: ft.Event[ft.NavigationBar]) -> None:
        _montar_aba(int(evento.control.selected_index or 0))
        page.update()

    barra_navegacao = ft.NavigationBar(
        selected_index=0,
        bgcolor=paleta_inicial.card,
        indicator_color=paleta_inicial.primary_surface,
        on_change=ao_trocar_aba,
        destinations=[
            ft.NavigationBarDestination(
                icon=ft.Icons.FITNESS_CENTER_OUTLINED,
                selected_icon=ft.Icons.FITNESS_CENTER,
                label="Treinar",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.DIRECTIONS_RUN_OUTLINED,
                selected_icon=ft.Icons.DIRECTIONS_RUN,
                label="Cardio",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.LIST_ALT_OUTLINED,
                selected_icon=ft.Icons.LIST_ALT,
                label="Fichas",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.SHOW_CHART_OUTLINED,
                selected_icon=ft.Icons.SHOW_CHART,
                label="Evolução",
            ),
            ft.NavigationBarDestination(
                icon=ft.Icons.RESTAURANT_OUTLINED,
                selected_icon=ft.Icons.RESTAURANT,
                label="Nutri",
            ),
        ],
    )

    def aplicar_paleta_app(recarregar_view: bool = False) -> None:
        pal = get_palette(page)
        page.bgcolor = pal.bg
        conteudo_principal.bgcolor = pal.bg
        barra_navegacao.bgcolor = pal.card
        barra_navegacao.indicator_color = pal.primary_surface
        btn_config_tema.icon_color = pal.text_muted
        txt_status_tema.color = pal.text_muted
        txt_status_tema.style = ft.TextStyle(letter_spacing=2, color=pal.text_muted)
        if recarregar_view and intro_concluida:
            _montar_aba(aba_atual)
        page.update()

    def abrir_painel_aparencia(_: Any = None) -> None:
        pal = get_palette(page)
        modo_atual = get_config("theme_mode", "system").strip().lower()

        opcoes_tema = [
            ("system", "Sistema", ft.Icons.BRIGHTNESS_AUTO_ROUNDED),
            ("light", "Claro", ft.Icons.LIGHT_MODE_ROUNDED),
            ("dark", "Escuro", ft.Icons.DARK_MODE_ROUNDED),
        ]

        def _selecionar_tema(novo_modo: str) -> None:
            set_config("theme_mode", novo_modo)
            page.theme_mode = resolve_theme_mode(novo_modo)
            try:
                page.pop_dialog()
            except Exception:
                pass
            aplicar_paleta_app(recarregar_view=True)

        cards_opcoes: list[ft.Control] = []
        for chave_modo, titulo_modo, icone_modo in opcoes_tema:
            ativo = chave_modo == modo_atual
            cards_opcoes.append(
                ft.Container(
                    expand=True,
                    bgcolor=pal.primary_surface if ativo else pal.surface,
                    border=ft.Border.all(
                        2 if ativo else 1,
                        pal.primary if ativo else pal.border,
                    ),
                    border_radius=14,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=16),
                    animate=ft.Animation(200, ft.AnimationCurve.EASE_OUT),
                    on_click=lambda _, m=chave_modo: _selecionar_tema(m),
                    content=ft.Column(
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                        controls=[
                            ft.Icon(
                                icone_modo,
                                color=pal.primary if ativo else pal.text_muted,
                                size=26,
                            ),
                            ft.Text(
                                titulo_modo,
                                size=13,
                                weight=ft.FontWeight.BOLD
                                if ativo
                                else ft.FontWeight.W_500,
                                color=pal.primary if ativo else pal.text_muted,
                            ),
                        ],
                    ),
                )
            )

        sheet_aparencia = ft.BottomSheet(
            bgcolor=pal.card,
            shape=ft.RoundedRectangleBorder(
                radius=ft.BorderRadius.only(top_left=24, top_right=24)
            ),
            content=ft.Container(
                padding=ft.Padding.only(left=20, right=20, top=12, bottom=28),
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=16,
                    controls=[
                        ft.Container(
                            width=40,
                            height=4,
                            bgcolor=pal.border,
                            border_radius=2,
                        ),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(
                                            "Aparência",
                                            size=18,
                                            weight=ft.FontWeight.BOLD,
                                            color=pal.text,
                                        ),
                                        ft.Text(
                                            "Escolha o tema visual do aplicativo",
                                            size=12,
                                            color=pal.text_muted,
                                        ),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE_ROUNDED,
                                    icon_color=pal.text_muted,
                                    width=32,
                                    height=32,
                                    icon_size=18,
                                    on_click=lambda _: page.pop_dialog(),
                                ),
                            ],
                        ),
                        ft.Row(
                            spacing=10,
                            controls=cards_opcoes,
                        ),
                    ],
                ),
            ),
        )
        page.show_dialog(sheet_aparencia)

    btn_config_tema.on_click = abrir_painel_aparencia
    page.on_platform_brightness_change = lambda _: aplicar_paleta_app(
        recarregar_view=True
    )

    # Camada 1 - Halo de Energia Radial
    halo_radial = ft.Container(
        width=180,
        height=180,
        border_radius=90,
        bgcolor=paleta_inicial.primary_surface,
        shadow=ft.BoxShadow(
            color=paleta_inicial.primary_border,
            blur_radius=80,
            spread_radius=12,
        ),
        scale=0.4,
        opacity=0.0,
        animate_scale=ft.Animation(600, ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=ft.Animation(500, ft.AnimationCurve.EASE_OUT),
    )

    # Camada 2 - Cantoneiras HUD (Mira de Precisao 260x260)
    quadro_hud = ft.Container(
        width=260,
        height=260,
        scale=1.25,
        opacity=0.0,
        animate_scale=ft.Animation(520, ft.AnimationCurve.EASE_OUT_EXPO),
        animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_OUT),
        content=ft.Stack(
            controls=[
                ft.Container(
                    width=24,
                    height=24,
                    top=0,
                    left=0,
                    border=ft.Border.only(
                        top=ft.BorderSide(2.5, paleta_inicial.primary),
                        left=ft.BorderSide(2.5, paleta_inicial.accent),
                    ),
                ),
                ft.Container(
                    width=24,
                    height=24,
                    top=0,
                    right=0,
                    border=ft.Border.only(
                        top=ft.BorderSide(2.5, paleta_inicial.primary),
                        right=ft.BorderSide(2.5, paleta_inicial.accent),
                    ),
                ),
                ft.Container(
                    width=24,
                    height=24,
                    bottom=0,
                    left=0,
                    border=ft.Border.only(
                        bottom=ft.BorderSide(2.5, paleta_inicial.accent),
                        left=ft.BorderSide(2.5, paleta_inicial.primary),
                    ),
                ),
                ft.Container(
                    width=24,
                    height=24,
                    bottom=0,
                    right=0,
                    border=ft.Border.only(
                        bottom=ft.BorderSide(2.5, paleta_inicial.accent),
                        right=ft.BorderSide(2.5, paleta_inicial.primary),
                    ),
                ),
            ],
        ),
    )

    # Camada 3 - Emblema Central "P4 WORKOUT" e Feixe Laser
    bloco_logo_p4 = ft.Container(
        scale=0.6,
        opacity=0.0,
        animate_scale=ft.Animation(520, ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_OUT),
        content=ft.Text(
            size=64,
            weight=ft.FontWeight.W_900,
            spans=[
                ft.TextSpan(
                    "P",
                    ft.TextStyle(
                        color=paleta_inicial.text,
                        weight=ft.FontWeight.W_900,
                    ),
                ),
                ft.TextSpan(
                    "4",
                    ft.TextStyle(
                        color=paleta_inicial.primary,
                        weight=ft.FontWeight.W_900,
                        shadow=ft.BoxShadow(
                            color=paleta_inicial.primary_border,
                            blur_radius=24,
                            spread_radius=2,
                        ),
                    ),
                ),
            ],
        ),
    )

    feixe_laser = ft.Container(
        width=0,
        height=3,
        border_radius=2,
        gradient=ft.LinearGradient(
            colors=[
                paleta_inicial.primary,
                paleta_inicial.accent,
                paleta_inicial.primary,
            ]
        ),
        shadow=ft.BoxShadow(
            color=paleta_inicial.primary_border,
            blur_radius=12,
            spread_radius=1,
        ),
        animate_size=ft.Animation(450, ft.AnimationCurve.EASE_OUT_EXPO),
    )

    bloco_txt_workout = ft.Container(
        opacity=0.0,
        offset=ft.Offset(0.0, 0.4),
        animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_OUT),
        animate_offset=ft.Animation(420, ft.AnimationCurve.EASE_OUT_CUBIC),
        content=ft.Text(
            "W O R K O U T",
            size=18,
            weight=ft.FontWeight.W_900,
            color=paleta_inicial.text,
            style=ft.TextStyle(letter_spacing=6, color=paleta_inicial.text),
        ),
    )

    # Camada 4 - Barra de Telemetria na Base
    preenchimento_telemetria = ft.Container(
        width=0,
        height=2,
        border_radius=2,
        gradient=ft.LinearGradient(
            colors=[paleta_inicial.primary, paleta_inicial.accent]
        ),
        animate_size=ft.Animation(950, ft.AnimationCurve.EASE_OUT_EXPO),
    )

    painel_telemetria_base = ft.Container(
        bottom=36,
        left=0,
        right=0,
        opacity=0.0,
        animate_opacity=ft.Animation(350, ft.AnimationCurve.EASE_OUT),
        content=ft.Column(
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.Text(
                    "INITIALIZING PERFORMANCE ENGINE...",
                    size=10,
                    weight=ft.FontWeight.BOLD,
                    color=paleta_inicial.text_muted,
                    style=ft.TextStyle(
                        letter_spacing=2, color=paleta_inicial.text_muted
                    ),
                ),
                ft.Container(
                    width=160,
                    height=2,
                    bgcolor=paleta_inicial.border,
                    border_radius=2,
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=preenchimento_telemetria,
                ),
            ],
        ),
    )

    tela_intro = ft.Container(
        expand=True,
        bgcolor=paleta_inicial.bg,
        scale=1.0,
        opacity=1.0,
        animate_scale=ft.Animation(300, ft.AnimationCurve.EASE_IN_BACK),
        animate_opacity=ft.Animation(300, ft.AnimationCurve.EASE_IN),
        content=ft.Stack(
            expand=True,
            controls=[
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    content=halo_radial,
                ),
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    content=quadro_hud,
                ),
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=10,
                        controls=[
                            bloco_logo_p4,
                            feixe_laser,
                            bloco_txt_workout,
                        ],
                    ),
                ),
                painel_telemetria_base,
            ],
        ),
    )

    raiz_safe_area = ft.SafeArea(expand=True, content=tela_intro)
    page.add(raiz_safe_area)

    async def _executar_animacao_abertura() -> None:
        nonlocal intro_concluida
        await asyncio.sleep(0.05)
        halo_radial.scale = 1.0
        halo_radial.opacity = 1.0
        quadro_hud.scale = 1.0
        quadro_hud.opacity = 1.0
        bloco_logo_p4.scale = 1.0
        bloco_logo_p4.opacity = 1.0
        painel_telemetria_base.opacity = 1.0
        page.update()

        await asyncio.sleep(0.30)
        feixe_laser.width = 210
        bloco_txt_workout.opacity = 1.0
        bloco_txt_workout.offset = ft.Offset(0.0, 0.0)
        preenchimento_telemetria.width = 160
        page.update()

        await asyncio.sleep(1.20)
        tela_intro.scale = 1.15
        tela_intro.opacity = 0.0
        page.update()

        await asyncio.sleep(0.30)
        intro_concluida = True
        _montar_aba(0)
        raiz_safe_area.content = conteudo_principal
        page.navigation_bar = barra_navegacao
        aplicar_paleta_app(recarregar_view=False)

    if hasattr(page, "run_task"):
        page.run_task(_executar_animacao_abertura)


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
