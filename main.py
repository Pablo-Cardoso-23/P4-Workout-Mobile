import asyncio
from datetime import date
from pathlib import Path
from typing import Any

import flet as ft

from core.security import MAX_BACKUP_BYTES
from core.seed import init_db
from core.theme import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    build_card_shadow,
    get_palette,
    resolve_theme_mode,
)
from models.config_models import get_config, set_config
from services.backup_service import exportar_backup_json, importar_backup_json
from services.streak_service import (
    definir_meta_semanal_ofensiva,
    obter_meta_semanal_ofensiva,
)
from views.cardio_view import build_cardio_view
from views.coach_view import abrir_p4_coach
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
    file_picker = ft.FilePicker()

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

    icone_btn_coach = ft.Icon(
        ft.Icons.AUTO_AWESOME_OUTLINED,
        size=15,
        color=paleta_inicial.primary,
    )
    texto_btn_coach = ft.Text(
        "Coach",
        size=12,
        weight=ft.FontWeight.BOLD,
        color=paleta_inicial.primary,
    )
    btn_p4_coach = ft.Container(
        bgcolor=paleta_inicial.primary_surface,
        border=ft.Border.all(1, paleta_inicial.primary_border),
        border_radius=16,
        padding=ft.Padding.symmetric(horizontal=10, vertical=5),
        tooltip="Abrir P4 Coach",
        ink=True,
        on_click=lambda _: abrir_p4_coach(page),
        content=ft.Row(
            spacing=5,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[icone_btn_coach, texto_btn_coach],
        ),
    )

    btn_config_tema = ft.IconButton(
        icon=ft.Icons.SETTINGS_OUTLINED,
        icon_color=paleta_inicial.text_muted,
        icon_size=20,
        width=36,
        height=36,
        tooltip="Configurações",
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
                ft.Row(
                    spacing=4,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[btn_p4_coach, btn_config_tema],
                ),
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
        btn_p4_coach.bgcolor = pal.primary_surface
        btn_p4_coach.border = ft.Border.all(1, pal.primary_border)
        icone_btn_coach.color = pal.primary
        texto_btn_coach.color = pal.primary
        txt_status_tema.color = pal.text_muted
        txt_status_tema.style = ft.TextStyle(letter_spacing=2, color=pal.text_muted)
        if recarregar_view and intro_concluida:
            _montar_aba(aba_atual)
        page.update()

    def _notificar(mensagem: str, erro: bool = False) -> None:
        pal = get_palette(page)
        page.show_dialog(
            ft.SnackBar(
                bgcolor=pal.danger if erro else pal.card,
                content=ft.Text(
                    mensagem,
                    color=pal.on_primary if erro else pal.text,
                    weight=ft.FontWeight.BOLD,
                ),
            )
        )

    def _abrir_confirmacao_restauracao(
        conteudo_json: str, nome_arquivo: str
    ) -> None:
        pal = get_palette(page)

        def _confirmar_restauracao(_: Any = None) -> None:
            try:
                page.pop_dialog()
            except Exception:
                pass
            try:
                resumo = importar_backup_json(conteudo_json)
                modo_restaurado = get_config("theme_mode", "system")
                page.theme_mode = resolve_theme_mode(modo_restaurado)
                aplicar_paleta_app(recarregar_view=True)
                total_reg = sum(resumo.values())
                qtd_treinos = resumo.get("sessoes_treino", 0)
                qtd_fichas = resumo.get("fichas", 0)
                _notificar(
                    f"Backup restaurado: {total_reg} registros ({qtd_treinos} treinos, {qtd_fichas} fichas)."
                )
            except Exception as exc:
                _notificar(f"Erro ao restaurar backup: {exc}", erro=True)

        dlg_confirmar = ft.AlertDialog(
            bgcolor=pal.card,
            shape=ft.RoundedRectangleBorder(
                radius=14,
                side=ft.BorderSide(width=1, color=pal.primary_border),
            ),
            title=ft.Text(
                "Restaurar Backup?",
                size=16,
                weight=ft.FontWeight.BOLD,
                color=pal.text,
            ),
            content=ft.Text(
                f"Os dados atuais do aplicativo serao substituidos pelo arquivo '{nome_arquivo}'. Deseja continuar?",
                size=13,
                color=pal.text_muted,
            ),
            actions=[
                ft.TextButton(
                    content="Cancelar",
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    content="Restaurar",
                    bgcolor=pal.primary,
                    color=pal.on_primary,
                    on_click=_confirmar_restauracao,
                ),
            ],
        )
        page.show_dialog(dlg_confirmar)

    async def _executar_exportar_backup() -> None:
        nome_padrao = f"p4workout_backup_{date.today().strftime('%Y%m%d')}.json"
        try:
            conteudo = exportar_backup_json()
            dados_bytes = conteudo.encode("utf-8")
            caminho = await file_picker.save_file(
                dialog_title="Exportar Backup P4 Workout",
                file_name=nome_padrao,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                src_bytes=dados_bytes,
            )
            if caminho is None:
                _notificar("Exportacao cancelada.")
                return
            _notificar(f"Backup exportado com sucesso: {nome_padrao}")
        except Exception as exc:
            _notificar(f"Erro ao exportar backup: {exc}", erro=True)

    async def _executar_restaurar_backup() -> None:
        try:
            arquivos = await file_picker.pick_files(
                dialog_title="Selecionar Backup P4 Workout",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                allow_multiple=False,
                with_data=True,
            )
            if not arquivos:
                _notificar("Restauracao cancelada.")
                return
            arquivo = arquivos[0]
            tamanho_informado = getattr(arquivo, "size", None)
            if isinstance(tamanho_informado, int) and tamanho_informado > MAX_BACKUP_BYTES:
                _notificar(
                    "O arquivo selecionado excede o limite maximo de 10 MB.",
                    erro=True,
                )
                return
            bruto: bytes | None = getattr(arquivo, "bytes", None)
            if bruto is None and getattr(arquivo, "path", None):
                caminho_arq = Path(str(arquivo.path))
                if caminho_arq.stat().st_size > MAX_BACKUP_BYTES:
                    _notificar(
                        "O arquivo selecionado excede o limite maximo de 10 MB.",
                        erro=True,
                    )
                    return
                bruto = caminho_arq.read_bytes()
            if bruto is None:
                _notificar("Nao foi possivel ler o arquivo selecionado.", erro=True)
                return
            if len(bruto) > MAX_BACKUP_BYTES:
                _notificar(
                    "O arquivo selecionado excede o limite maximo de 10 MB.",
                    erro=True,
                )
                return
            conteudo_json = bruto.decode("utf-8")
            nome_arq = str(getattr(arquivo, "name", "backup.json") or "backup.json")
            _abrir_confirmacao_restauracao(conteudo_json, nome_arq)
        except UnicodeDecodeError:
            _notificar("O arquivo selecionado nao esta codificado em UTF-8.", erro=True)
        except Exception as exc:
            _notificar(f"Erro ao abrir backup: {exc}", erro=True)

    def _iniciar_exportacao(_: Any = None) -> None:
        try:
            page.pop_dialog()
        except Exception:
            pass
        if hasattr(page, "run_task"):
            page.run_task(_executar_exportar_backup)

    def _iniciar_restauracao(_: Any = None) -> None:
        try:
            page.pop_dialog()
        except Exception:
            pass
        if hasattr(page, "run_task"):
            page.run_task(_executar_restaurar_backup)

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

        meta_ofensiva_atual = obter_meta_semanal_ofensiva()
        botoes_meta_ofensiva: list[tuple[int, ft.Container, ft.Text]] = []

        def _selecionar_meta_ofensiva(dias_alvo: int) -> None:
            definir_meta_semanal_ofensiva(dias_alvo)
            for num_d, cont_d, txt_d in botoes_meta_ofensiva:
                ativo_d = num_d == dias_alvo
                cont_d.bgcolor = pal.primary if ativo_d else pal.surface
                cont_d.border = None if ativo_d else ft.Border.all(1, pal.border)
                txt_d.color = pal.on_primary if ativo_d else pal.text
                txt_d.weight = (
                    ft.FontWeight.BOLD if ativo_d else ft.FontWeight.W_500
                )
            if aba_atual == 0 and intro_concluida:
                _montar_aba(0)
            page.update()

        for dia_num in range(1, 8):
            ativo_meta = dia_num == meta_ofensiva_atual
            txt_num = ft.Text(
                str(dia_num),
                size=13,
                weight=ft.FontWeight.BOLD if ativo_meta else ft.FontWeight.W_500,
                color=pal.on_primary if ativo_meta else pal.text,
            )
            cont_num = ft.Container(
                expand=True,
                height=38,
                border_radius=10,
                alignment=ft.Alignment.CENTER,
                bgcolor=pal.primary if ativo_meta else pal.surface,
                border=None if ativo_meta else ft.Border.all(1, pal.border),
                ink=True,
                animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT),
                on_click=lambda _, d_val=dia_num: _selecionar_meta_ofensiva(d_val),
                content=txt_num,
            )
            botoes_meta_ofensiva.append((dia_num, cont_num, txt_num))

        sheet_aparencia = ft.BottomSheet(
            bgcolor=pal.card,
            scrollable=True,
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
                        ft.Divider(height=1, color=pal.border),
                        ft.Column(
                            spacing=8,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                            controls=[
                                ft.Text(
                                    "Meta Semanal de Ofensiva",
                                    size=15,
                                    weight=ft.FontWeight.BOLD,
                                    color=pal.text,
                                ),
                                ft.Row(
                                    spacing=6,
                                    controls=[c for _, c, _ in botoes_meta_ofensiva],
                                ),
                                ft.Text(
                                    "Folgas e reposicoes de feriados na mesma semana preservam sua sequencia.",
                                    size=11,
                                    color=pal.text_muted,
                                ),
                            ],
                        ),
                        ft.Divider(height=1, color=pal.border),
                        ft.Column(
                            spacing=4,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                            controls=[
                                ft.Text(
                                    "Dados e Backup",
                                    size=15,
                                    weight=ft.FontWeight.BOLD,
                                    color=pal.text,
                                ),
                                ft.Text(
                                    "Exporte ou restaure todo o historico local em JSON",
                                    size=12,
                                    color=pal.text_muted,
                                ),
                            ],
                        ),
                        ft.Row(
                            spacing=10,
                            controls=[
                                ft.FilledButton(
                                    content="Exportar Backup",
                                    icon=ft.Icons.UPLOAD_FILE_ROUNDED,
                                    expand=True,
                                    bgcolor=pal.primary,
                                    color=pal.on_primary,
                                    style=ft.ButtonStyle(
                                        padding=ft.Padding.symmetric(
                                            horizontal=10, vertical=12
                                        ),
                                        shape=ft.RoundedRectangleBorder(radius=12),
                                    ),
                                    on_click=_iniciar_exportacao,
                                ),
                                ft.OutlinedButton(
                                    content="Restaurar Backup",
                                    icon=ft.Icons.DOWNLOAD_ROUNDED,
                                    expand=True,
                                    style=ft.ButtonStyle(
                                        padding=ft.Padding.symmetric(
                                            horizontal=10, vertical=12
                                        ),
                                        shape=ft.RoundedRectangleBorder(radius=12),
                                    ),
                                    on_click=_iniciar_restauracao,
                                ),
                            ],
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

    # Abertura Tematica - Haltere, Tipografia de Impacto e PT-BR
    halo_radial = ft.Container(
        width=170,
        height=170,
        border_radius=85,
        bgcolor=paleta_inicial.primary_surface,
        scale=0.5,
        opacity=0.0,
        animate_scale=ft.Animation(520, ft.AnimationCurve.EASE_OUT_CUBIC),
        animate_opacity=ft.Animation(420, ft.AnimationCurve.EASE_OUT),
    )

    sombras_emblema: list[ft.BoxShadow] = []
    if paleta_inicial.is_dark:
        sombras_emblema.append(
            ft.BoxShadow(
                color=paleta_inicial.primary_border,
                blur_radius=28,
                spread_radius=2,
            )
        )
    else:
        sombra_clara = build_card_shadow(paleta_inicial)
        if sombra_clara is not None:
            sombras_emblema.append(sombra_clara)
        sombras_emblema.append(
            ft.BoxShadow(
                color=paleta_inicial.primary_surface,
                blur_radius=18,
                spread_radius=1,
            )
        )

    emblema_haltere = ft.Container(
        width=92,
        height=92,
        border_radius=26,
        bgcolor=paleta_inicial.card,
        border=ft.Border.all(2, paleta_inicial.primary),
        shadow=sombras_emblema,
        alignment=ft.Alignment.CENTER,
        opacity=0.0,
        scale=1.35,
        rotate=-0.35,
        animate_opacity=ft.Animation(380, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(520, ft.AnimationCurve.EASE_OUT_BACK),
        animate_rotation=ft.Animation(520, ft.AnimationCurve.EASE_OUT_BACK),
        content=ft.Icon(
            ft.Icons.FITNESS_CENTER_ROUNDED,
            size=46,
            color=paleta_inicial.primary,
        ),
    )

    bloco_emblema = ft.Container(
        width=170,
        height=170,
        alignment=ft.Alignment.CENTER,
        content=ft.Stack(
            alignment=ft.Alignment.CENTER,
            controls=[
                halo_radial,
                emblema_haltere,
            ],
        ),
    )

    bloco_logo_p4 = ft.Container(
        scale=0.78,
        opacity=0.0,
        animate_scale=ft.Animation(460, ft.AnimationCurve.EASE_OUT_BACK),
        animate_opacity=ft.Animation(360, ft.AnimationCurve.EASE_OUT),
        content=ft.Text(
            size=58,
            weight=ft.FontWeight.W_900,
            italic=True,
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
                            blur_radius=18,
                            spread_radius=1,
                        ),
                    ),
                ),
            ],
        ),
    )

    barra_workout_esq = ft.Container(
        width=0,
        height=3,
        border_radius=2,
        bgcolor=paleta_inicial.primary,
        animate_size=ft.Animation(420, ft.AnimationCurve.EASE_OUT_EXPO),
    )

    barra_workout_dir = ft.Container(
        width=0,
        height=3,
        border_radius=2,
        bgcolor=paleta_inicial.primary,
        animate_size=ft.Animation(420, ft.AnimationCurve.EASE_OUT_EXPO),
    )

    bloco_faixa_workout = ft.Container(
        opacity=0.0,
        animate_opacity=ft.Animation(380, ft.AnimationCurve.EASE_OUT),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
            controls=[
                barra_workout_esq,
                ft.Text(
                    "WORKOUT",
                    size=18,
                    weight=ft.FontWeight.W_800,
                    color=paleta_inicial.text,
                    style=ft.TextStyle(
                        letter_spacing=8,
                        color=paleta_inicial.text,
                    ),
                ),
                barra_workout_dir,
            ],
        ),
    )

    bloco_subtitulo_ptbr = ft.Container(
        opacity=0.0,
        offset=ft.Offset(0.0, 0.4),
        animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_OUT),
        animate_offset=ft.Animation(420, ft.AnimationCurve.EASE_OUT_CUBIC),
        content=ft.Text(
            "FORÇA  •  HIPERTROFIA  •  EVOLUÇÃO",
            size=11,
            weight=ft.FontWeight.W_700,
            color=paleta_inicial.text_muted,
            style=ft.TextStyle(
                letter_spacing=2.5,
                color=paleta_inicial.text_muted,
            ),
        ),
    )

    preenchimento_barra_base = ft.Container(
        width=0,
        height=3,
        border_radius=2,
        bgcolor=paleta_inicial.primary,
        animate_size=ft.Animation(1050, ft.AnimationCurve.EASE_OUT_EXPO),
    )

    rodape_carregamento = ft.Container(
        bottom=36,
        left=0,
        right=0,
        opacity=0.0,
        animate_opacity=ft.Animation(340, ft.AnimationCurve.EASE_OUT),
        content=ft.Column(
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.Text(
                    "PREPARANDO SEUS TREINOS...",
                    size=10,
                    weight=ft.FontWeight.W_600,
                    color=paleta_inicial.text_muted,
                    style=ft.TextStyle(
                        letter_spacing=2,
                        color=paleta_inicial.text_muted,
                    ),
                ),
                ft.Container(
                    width=150,
                    height=3,
                    bgcolor=paleta_inicial.surface,
                    border_radius=2,
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=preenchimento_barra_base,
                ),
            ],
        ),
    )

    tela_intro = ft.Container(
        expand=True,
        bgcolor=paleta_inicial.bg,
        scale=1.0,
        opacity=1.0,
        animate_scale=ft.Animation(280, ft.AnimationCurve.EASE_IN),
        animate_opacity=ft.Animation(280, ft.AnimationCurve.EASE_IN),
        content=ft.Stack(
            expand=True,
            controls=[
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Column(
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                        controls=[
                            bloco_emblema,
                            bloco_logo_p4,
                            bloco_faixa_workout,
                            ft.Container(height=2),
                            bloco_subtitulo_ptbr,
                        ],
                    ),
                ),
                rodape_carregamento,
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
        emblema_haltere.opacity = 1.0
        emblema_haltere.scale = 1.0
        emblema_haltere.rotate = 0.0
        bloco_logo_p4.scale = 1.0
        bloco_logo_p4.opacity = 1.0
        rodape_carregamento.opacity = 1.0
        page.update()

        await asyncio.sleep(0.28)
        bloco_faixa_workout.opacity = 1.0
        barra_workout_esq.width = 42
        barra_workout_dir.width = 42
        bloco_subtitulo_ptbr.opacity = 1.0
        bloco_subtitulo_ptbr.offset = ft.Offset(0.0, 0.0)
        preenchimento_barra_base.width = 150
        page.update()

        await asyncio.sleep(1.17)
        tela_intro.scale = 1.06
        tela_intro.opacity = 0.0
        page.update()

        await asyncio.sleep(0.28)
        intro_concluida = True
        _montar_aba(0)
        raiz_safe_area.content = conteudo_principal
        page.navigation_bar = barra_navegacao
        aplicar_paleta_app(recarregar_view=False)

    if hasattr(page, "run_task"):
        page.run_task(_executar_animacao_abertura)


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
