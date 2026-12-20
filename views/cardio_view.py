import asyncio
from typing import Any
import unicodedata

import flet as ft

from services.cardio_service import (
    MODALIDADES_CARDIO,
    TABELA_METS,
    calcular_metricas_cardio,
    excluir_sessao_cardio,
    formatar_tempo_segundos,
    listar_sessoes_cardio,
    obter_resumo_cardio,
    registrar_sessao_cardio,
)
from core.theme import (
    build_card_shadow,
    build_input_border,
    build_logo_p4,
    get_palette,
)

ICONES_MODALIDADE: dict[str, ft.IconData] = {
    "Corrida Rua": ft.Icons.DIRECTIONS_RUN_ROUNDED,
    "Esteira": ft.Icons.DIRECTIONS_RUN_ROUNDED,
    "Ciclismo": ft.Icons.DIRECTIONS_BIKE_ROUNDED,
    "Escada": ft.Icons.STAIRS_ROUNDED,
    "Elíptico": ft.Icons.FITNESS_CENTER_ROUNDED,
    "Caminhada": ft.Icons.DIRECTIONS_WALK_ROUNDED,
    "HIIT": ft.Icons.BOLT_ROUNDED,
    "Bicicleta Indoor (Moderada)": ft.Icons.PEDAL_BIKE_ROUNDED,
    "Spinning / Bicicleta Indoor (Intensa)": ft.Icons.PEDAL_BIKE_ROUNDED,
    "Air Bike / Assault Bike": ft.Icons.DIRECTIONS_BIKE_ROUNDED,
    "Ciclismo ao Ar Livre": ft.Icons.DIRECTIONS_BIKE_ROUNDED,
    "Simulador de Escada (StairMaster)": ft.Icons.STAIRS_ROUNDED,
    "Elíptico / Transport": ft.Icons.FITNESS_CENTER_ROUNDED,
    "Remo Ergômetro": ft.Icons.ROWING_ROUNDED,
    "Caminhada Inclinada (Esteira)": ft.Icons.DIRECTIONS_WALK_ROUNDED,
    "Corrida na Esteira": ft.Icons.DIRECTIONS_RUN_ROUNDED,
    "Corrida de Rua": ft.Icons.DIRECTIONS_RUN_ROUNDED,
    "Pular Corda": ft.Icons.FITNESS_CENTER_ROUNDED,
    "HIIT / Circuito Funcional": ft.Icons.BOLT_ROUNDED,
    "Natação": ft.Icons.POOL_ROUNDED,
    "Esportes Coletivos (Basquete / Futebol)": ft.Icons.SPORTS_BASKETBALL_ROUNDED,
}


def _normalizar_busca(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).strip().lower()


def build_cardio_view(page: ft.Page) -> ft.Control:
    """Constrói a view modular dedicada de Cardio & Corrida."""
    pal = get_palette(page)
    cronometro_segundos: int = 0
    cronometro_rodando: bool = False
    cronometro_token: int = 0
    aguardando_finalizacao_ao_vivo: bool = False
    form_manual_visivel: bool = False

    container_raiz = ft.Column(
        scroll=ft.ScrollMode.HIDDEN,
        expand=True,
        spacing=16,
    )

    def notificar(mensagem: str, erro: bool = False) -> None:
        page.show_dialog(
            ft.SnackBar(
                content=ft.Text(
                    mensagem,
                    color=pal.on_primary,
                    weight=ft.FontWeight.BOLD,
                ),
                bgcolor=pal.danger if erro else pal.primary,
            )
        )

    txt_display_cronometro = ft.Text(
        "00:00",
        size=34,
        weight=ft.FontWeight.W_900,
        color=pal.text,
    )
    txt_preview_vivo = ft.Text(
        "Pronto para iniciar",
        size=12,
        color=pal.text_muted,
    )

    modalidade_vivo_selecionada: str = "Corrida Rua"
    modalidade_manual_selecionada: str = "Corrida Rua"

    txt_mod_vivo_titulo = ft.Text(
        modalidade_vivo_selecionada,
        size=13,
        weight=ft.FontWeight.BOLD,
        color=pal.text,
        expand=True,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    txt_mod_vivo_sub = ft.Text(
        f"Modalidade ao Vivo • {TABELA_METS.get(modalidade_vivo_selecionada, 8.0):g} METs",
        size=11,
        color=pal.primary,
    )

    txt_mod_manual_titulo = ft.Text(
        modalidade_manual_selecionada,
        size=13,
        weight=ft.FontWeight.BOLD,
        color=pal.text,
        expand=True,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    txt_mod_manual_sub = ft.Text(
        f"Modalidade • {TABELA_METS.get(modalidade_manual_selecionada, 8.0):g} METs",
        size=11,
        color=pal.primary,
    )

    def _atualizar_previa_vivo() -> None:
        if cronometro_rodando:
            txt_preview_vivo.value = f"Em andamento • {modalidade_vivo_selecionada}"
            txt_preview_vivo.color = pal.primary
        elif aguardando_finalizacao_ao_vivo:
            try:
                dist_v = float((tf_dist_vivo.value or "0").replace(",", "."))
            except ValueError:
                dist_v = 0.0
            dur_est = cronometro_segundos if cronometro_segundos > 0 else 60
            prev = calcular_metricas_cardio(
                modalidade_vivo_selecionada,
                dur_est,
                dist_v,
            )
            pace_txt = prev["pace_medio_str"] or "-- /km"
            txt_preview_vivo.value = (
                f"Prévia: Pace {pace_txt} • ~{prev['calorias_estimadas']} kcal"
            )
            txt_preview_vivo.color = pal.primary

    def abrir_modal_modalidade_cardio(modo: str) -> None:
        lista_filtrada = ft.ListView(
            height=260,
            spacing=4,
        )

        def _selecionar_mod(mod_nome: str) -> None:
            nonlocal modalidade_vivo_selecionada, modalidade_manual_selecionada
            met_val = TABELA_METS.get(mod_nome, 8.0)
            if modo == "vivo":
                modalidade_vivo_selecionada = mod_nome
                txt_mod_vivo_titulo.value = mod_nome
                txt_mod_vivo_sub.value = f"Modalidade ao Vivo • {met_val:g} METs"
                _atualizar_previa_vivo()
            else:
                modalidade_manual_selecionada = mod_nome
                txt_mod_manual_titulo.value = mod_nome
                txt_mod_manual_sub.value = f"Modalidade • {met_val:g} METs"
            page.pop_dialog()
            page.update()

        def _popular_modalidades(termo_busca: str = "") -> None:
            termo = _normalizar_busca(termo_busca)
            atual_sel = (
                modalidade_vivo_selecionada
                if modo == "vivo"
                else modalidade_manual_selecionada
            )
            itens_lv: list[ft.Control] = []
            for mod in MODALIDADES_CARDIO:
                met_v = TABELA_METS.get(mod, 8.0)
                if not termo or termo in _normalizar_busca(mod):
                    selecionado = mod == atual_sel
                    icone_m = ICONES_MODALIDADE.get(
                        mod, ft.Icons.DIRECTIONS_RUN_ROUNDED
                    )
                    itens_lv.append(
                        ft.Container(
                            bgcolor=pal.primary_surface
                            if selecionado
                            else pal.surface,
                            border=ft.Border.all(
                                1,
                                pal.primary
                                if selecionado
                                else pal.border,
                            ),
                            border_radius=8,
                            padding=ft.Padding.symmetric(
                                horizontal=12, vertical=8
                            ),
                            on_click=lambda _, m_sel=mod: _selecionar_mod(m_sel),
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                spacing=8,
                                controls=[
                                    ft.Icon(
                                        icone_m,
                                        color=pal.primary,
                                        size=20,
                                    ),
                                    ft.Column(
                                        spacing=2,
                                        expand=True,
                                        controls=[
                                            ft.Text(
                                                mod,
                                                size=13,
                                                weight=ft.FontWeight.BOLD,
                                                color=pal.text,
                                            ),
                                            ft.Text(
                                                f"Gasto energético: ~{met_v:g} METs",
                                                size=11,
                                                color=pal.primary,
                                                weight=ft.FontWeight.W_500,
                                            ),
                                        ],
                                    ),
                                    ft.Icon(
                                        ft.Icons.CHECK_CIRCLE_ROUNDED
                                        if selecionado
                                        else ft.Icons.CHEVRON_RIGHT_ROUNDED,
                                        color=pal.primary
                                        if selecionado
                                        else pal.text_muted,
                                        size=18,
                                    ),
                                ],
                            ),
                        )
                    )
            if not itens_lv:
                itens_lv.append(
                    ft.Container(
                        padding=16,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Text(
                            "Nenhuma modalidade encontrada.",
                            size=12,
                            color=pal.text_muted,
                        ),
                    )
                )
            lista_filtrada.controls = itens_lv

        tf_busca_mod = ft.TextField(
            hint_text="Buscar modalidade...",
            autofocus=True,
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            on_change=lambda e: (
                _popular_modalidades(e.control.value or ""),
                page.update(),
            ),
        )

        _popular_modalidades("")

        dlg_mod = ft.AlertDialog(
            bgcolor=pal.card,
            shape=ft.RoundedRectangleBorder(
                radius=14,
                side=ft.BorderSide(width=1, color=pal.primary_border),
            ),
            title=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(
                        "Selecionar Modalidade Cardio",
                        size=16,
                        weight=ft.FontWeight.BOLD,
                        color=pal.text,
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
            content=ft.Container(
                width=320,
                content=ft.Column(
                    tight=True,
                    spacing=10,
                    controls=[
                        tf_busca_mod,
                        lista_filtrada,
                    ],
                ),
            ),
        )
        page.show_dialog(dlg_mod)

    btn_seletor_modalidade_vivo = ft.Container(
        expand=True,
        bgcolor=pal.surface,
        border=ft.Border.all(1, pal.border),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        on_click=lambda _: abrir_modal_modalidade_cardio("vivo"),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.Icon(
                    ft.Icons.DIRECTIONS_RUN_ROUNDED,
                    color=pal.primary,
                    size=20,
                ),
                ft.Column(
                    spacing=1,
                    expand=True,
                    controls=[
                        txt_mod_vivo_titulo,
                        txt_mod_vivo_sub,
                    ],
                ),
                ft.Icon(
                    ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED,
                    color=pal.primary,
                    size=22,
                ),
            ],
        ),
    )

    btn_seletor_modalidade_manual = ft.Container(
        expand=True,
        bgcolor=pal.surface,
        border=ft.Border.all(1, pal.border),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        on_click=lambda _: abrir_modal_modalidade_cardio("manual"),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
            controls=[
                ft.Icon(
                    ft.Icons.SEARCH_ROUNDED,
                    color=pal.primary,
                    size=20,
                ),
                ft.Column(
                    spacing=1,
                    expand=True,
                    controls=[
                        txt_mod_manual_titulo,
                        txt_mod_manual_sub,
                    ],
                ),
                ft.Icon(
                    ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED,
                    color=pal.primary,
                    size=22,
                ),
            ],
        ),
    )

    tf_dist_vivo = ft.TextField(
        label="Distância Percorrida (km)",
        value="5.0",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_fc_vivo = ft.TextField(
        label="FC Média (bpm)",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=125,
    )
    tf_rpe_vivo = ft.TextField(
        label="RPE (1-10)",
        value="7",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=95,
    )

    tf_tempo_min_manual = ft.TextField(
        label="Tempo (min)",
        value="30",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_dist_manual = ft.TextField(
        label="Distância (km)",
        value="5.0",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_fc_manual = ft.TextField(
        label="FC Média (opc)",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_rpe_manual = ft.TextField(
        label="RPE (1-10)",
        value="8",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=100,
    )

    async def _loop_cronometro_async(meu_token: int) -> None:
        nonlocal cronometro_segundos
        while cronometro_rodando and cronometro_token == meu_token:
            await asyncio.sleep(1)
            if not cronometro_rodando or cronometro_token != meu_token:
                break
            cronometro_segundos += 1
            txt_display_cronometro.value = formatar_tempo_segundos(
                cronometro_segundos
            )
            txt_display_cronometro.color = pal.primary
            try:
                page.update()
            except Exception:
                break

    def alternar_iniciar_pausar(_: Any = None) -> None:
        nonlocal cronometro_rodando, cronometro_token
        cronometro_rodando = not cronometro_rodando
        cronometro_token += 1
        if cronometro_rodando:
            txt_preview_vivo.value = (
                f"Em andamento • {modalidade_vivo_selecionada}"
            )
            txt_preview_vivo.color = pal.primary
            if hasattr(page, "run_task"):
                page.run_task(_loop_cronometro_async, cronometro_token)
        else:
            txt_preview_vivo.value = "Cronômetro pausado"
            txt_preview_vivo.color = pal.text_muted
        renderizar(atualizar_pagina=True)

    def zerar_cronometro(_: Any = None) -> None:
        nonlocal cronometro_rodando, cronometro_segundos, cronometro_token, aguardando_finalizacao_ao_vivo
        cronometro_token += 1
        cronometro_rodando = False
        cronometro_segundos = 0
        aguardando_finalizacao_ao_vivo = False
        txt_display_cronometro.value = "00:00"
        txt_display_cronometro.color = pal.text
        txt_preview_vivo.value = "Pronto para iniciar"
        txt_preview_vivo.color = pal.text_muted
        renderizar(atualizar_pagina=True)

    def abrir_finalizacao_vivo(_: Any = None) -> None:
        nonlocal cronometro_rodando, cronometro_token, aguardando_finalizacao_ao_vivo
        cronometro_token += 1
        cronometro_rodando = False
        if cronometro_segundos <= 0:
            cronometro_segundos_estimado = 60
        else:
            cronometro_segundos_estimado = cronometro_segundos
        aguardando_finalizacao_ao_vivo = True
        try:
            dist_v = float((tf_dist_vivo.value or "0").replace(",", "."))
        except ValueError:
            dist_v = 0.0
        prev = calcular_metricas_cardio(
            modalidade_vivo_selecionada,
            cronometro_segundos_estimado,
            dist_v,
        )
        pace_txt = prev["pace_medio_str"] or "-- /km"
        txt_preview_vivo.value = (
            f"Prévia: Pace {pace_txt} • ~{prev['calorias_estimadas']} kcal"
        )
        txt_preview_vivo.color = pal.primary
        renderizar(atualizar_pagina=True)

    def salvar_cardio_ao_vivo(_: Any = None) -> None:
        nonlocal cronometro_segundos, aguardando_finalizacao_ao_vivo
        duracao_final = max(1, cronometro_segundos)
        try:
            dist_val = float((tf_dist_vivo.value or "0").replace(",", "."))
            fc_val = (
                int(tf_fc_vivo.value)
                if (tf_fc_vivo.value and tf_fc_vivo.value.strip())
                else None
            )
            rpe_val = int(tf_rpe_vivo.value or "7")
            sessao = registrar_sessao_cardio(
                modalidade=modalidade_vivo_selecionada,
                duracao_segundos=duracao_final,
                distancia_km=dist_val,
                fc_media=fc_val,
                percepcao_esforco=rpe_val,
            )
            zerar_cronometro()
            notificar(
                f"{sessao.modalidade} salva! Pace: {sessao.pace_medio_str or 'N/A'} ({sessao.calorias_estimadas} kcal)"
            )
        except Exception as exc:
            notificar(str(exc), erro=True)

    def alternar_form_manual(_: Any = None) -> None:
        nonlocal form_manual_visivel
        form_manual_visivel = not form_manual_visivel
        renderizar(atualizar_pagina=True)

    def salvar_cardio_manual(_: Any = None) -> None:
        nonlocal form_manual_visivel
        try:
            minutos = float((tf_tempo_min_manual.value or "0").replace(",", "."))
            duracao_seg = int(round(minutos * 60))
            dist_val = float((tf_dist_manual.value or "0").replace(",", "."))
            fc_val = (
                int(tf_fc_manual.value)
                if (tf_fc_manual.value and tf_fc_manual.value.strip())
                else None
            )
            rpe_val = int(tf_rpe_manual.value or "7")
            sessao = registrar_sessao_cardio(
                modalidade=modalidade_manual_selecionada,
                duracao_segundos=duracao_seg,
                distancia_km=dist_val,
                fc_media=fc_val,
                percepcao_esforco=rpe_val,
            )
            form_manual_visivel = False
            notificar(
                f"Cardio registrado! {sessao.distancia_km:g} km • Pace {sessao.pace_medio_str or 'N/A'}"
            )
            renderizar(atualizar_pagina=True)
        except Exception as exc:
            notificar(str(exc), erro=True)

    def remover_sessao(sessao_id: int) -> None:
        excluir_sessao_cardio(sessao_id)
        notificar("Sessão de cardio removida.")
        renderizar(atualizar_pagina=True)

    def construir_card_kpi(
        titulo: str, valor: str, subtitulo: str, icone: ft.IconData
    ) -> ft.Container:
        return ft.Container(
            expand=True,
            bgcolor=pal.card,
            border=ft.Border.all(1, pal.border),
            shadow=build_card_shadow(pal),
            border_radius=12,
            padding=12,
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Icon(icone, color=pal.primary, size=20),
                    ft.Text(
                        valor,
                        size=17,
                        weight=ft.FontWeight.BOLD,
                        color=pal.text,
                    ),
                    ft.Text(titulo, size=11, color=pal.text_muted),
                    ft.Text(subtitulo, size=10, color=pal.primary),
                ],
            ),
        )

    def renderizar(atualizar_pagina: bool = True) -> None:
        resumo = obter_resumo_cardio(dias=30)
        historico = listar_sessoes_cardio(limite=20)

        controles: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            build_logo_p4(pal),
                            ft.Text(
                                "Cardio, Corrida & Condicionamento",
                                size=12,
                                color=pal.text_muted,
                            ),
                        ],
                    ),
                    ft.OutlinedButton(
                        content="Registrar Cardio",
                        icon=ft.Icons.ADD_ROUNDED,
                        style=ft.ButtonStyle(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        ),
                        on_click=alternar_form_manual,
                    ),
                ],
            ),
            ft.Row(
                spacing=8,
                controls=[
                    construir_card_kpi(
                        "Distância (30d)",
                        f"{resumo['distancia_total_km']:.1f} km",
                        f"{resumo['total_sessoes']} sessões",
                        ft.Icons.DIRECTIONS_RUN_ROUNDED,
                    ),
                    construir_card_kpi(
                        "Tempo Total",
                        str(resumo["tempo_total_fmt"]),
                        f"{resumo['calorias_totais']} kcal",
                        ft.Icons.TIMER_OUTLINED,
                    ),
                    construir_card_kpi(
                        "Pace Médio",
                        str(resumo["pace_medio_geral"]),
                        "Ritmo 30d",
                        ft.Icons.SPEED_ROUNDED,
                    ),
                ],
            ),
        ]

        # Formulário Manual Rápido
        if form_manual_visivel:
            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.primary_border),
                    shadow=build_card_shadow(pal),
                    border_radius=14,
                    padding=16,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        "Registro Manual de Cardio",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=pal.text,
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.CLOSE_ROUNDED,
                                        icon_color=pal.text_muted,
                                        on_click=alternar_form_manual,
                                    ),
                                ],
                            ),
                            ft.Row(controls=[btn_seletor_modalidade_manual]),
                            ft.Row(
                                spacing=8,
                                controls=[tf_tempo_min_manual, tf_dist_manual],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[tf_fc_manual, tf_rpe_manual],
                            ),
                            ft.Button(
                                content="SALVAR SESSÃO CARDIO",
                                icon=ft.Icons.CHECK_ROUNDED,
                                bgcolor=pal.primary,
                                color=pal.on_primary,
                                width=float("inf"),
                                style=ft.ButtonStyle(
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=salvar_cardio_manual,
                            ),
                        ],
                    ),
                )
            )

        # Card Cronômetro ao Vivo
        controles_vivo: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        "CRONÔMETRO AO VIVO",
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color=pal.text_muted,
                        expand=True,
                    ),
                    ft.Icon(
                        ft.Icons.TIMER_ROUNDED,
                        color=pal.primary,
                        size=20,
                    ),
                ],
            ),
            ft.Row(controls=[btn_seletor_modalidade_vivo]),
            ft.Container(
                bgcolor=pal.surface,
                border=ft.Border.all(
                    1, pal.primary if cronometro_rodando else pal.border
                ),
                border_radius=12,
                padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Column(
                            spacing=2,
                            controls=[
                                txt_display_cronometro,
                                txt_preview_vivo,
                            ],
                        ),
                        ft.Row(
                            spacing=6,
                            controls=[
                                ft.IconButton(
                                    icon=(
                                        ft.Icons.PAUSE_CIRCLE_FILLED_ROUNDED
                                        if cronometro_rodando
                                        else ft.Icons.PLAY_CIRCLE_FILL_ROUNDED
                                    ),
                                    icon_color=pal.primary,
                                    icon_size=36,
                                    tooltip="Iniciar / Pausar",
                                    on_click=alternar_iniciar_pausar,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.RESTART_ALT_ROUNDED,
                                    icon_color=pal.text_muted,
                                    tooltip="Zerar",
                                    on_click=zerar_cronometro,
                                ),
                            ],
                        ),
                    ],
                ),
            ),
        ]

        if aguardando_finalizacao_ao_vivo:
            controles_vivo.extend(
                [
                    ft.Row(
                        spacing=8,
                        controls=[tf_dist_vivo, tf_fc_vivo, tf_rpe_vivo],
                    ),
                    ft.Button(
                        content="CONFIRMAR & SALVAR",
                        icon=ft.Icons.SAVE_ROUNDED,
                        bgcolor=pal.primary,
                        color=pal.on_primary,
                        width=float("inf"),
                        style=ft.ButtonStyle(
                            shape=ft.RoundedRectangleBorder(radius=10),
                        ),
                        on_click=salvar_cardio_ao_vivo,
                    ),
                ]
            )
        else:
            controles_vivo.append(
                ft.OutlinedButton(
                    content="Finalizar & Salvar",
                    icon=ft.Icons.FLAG_ROUNDED,
                    width=float("inf"),
                    on_click=abrir_finalizacao_vivo,
                )
            )

        controles.append(
            ft.Container(
                bgcolor=pal.card,
                border=ft.Border.all(1, pal.primary_border),
                shadow=build_card_shadow(pal),
                border_radius=14,
                padding=16,
                animate_opacity=ft.Animation(300, ft.AnimationCurve.EASE_OUT),
                animate_scale=ft.Animation(300, ft.AnimationCurve.EASE_OUT_BACK),
                content=ft.Column(spacing=12, controls=controles_vivo),
            )
        )

        # Histórico de Sessões
        controles.append(
            ft.Text(
                "HISTÓRICO DE SESSÕES AERÓBICAS",
                size=12,
                weight=ft.FontWeight.BOLD,
                color=pal.text_muted,
            )
        )

        if not historico:
            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.border),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=18,
                    content=ft.Text(
                        "Nenhuma sessão de cardio registrada ainda. Use o Cronômetro ao Vivo ou 'Registrar Cardio'.",
                        size=12,
                        color=pal.text_muted,
                    ),
                )
            )
        else:
            for sessao in historico:
                icone_mod = ICONES_MODALIDADE.get(
                    sessao.modalidade, ft.Icons.DIRECTIONS_RUN_ROUNDED
                )
                tempo_str = formatar_tempo_segundos(sessao.duracao_segundos)
                pace_badge = sessao.pace_medio_str or f"{sessao.velocidade_media_kmh:.1f} km/h"
                detalhes_fc = (
                    f" • {sessao.fc_media} bpm" if sessao.fc_media else ""
                )

                controles.append(
                    ft.Container(
                        bgcolor=pal.card,
                        border=ft.Border.all(1, pal.border),
                        shadow=build_card_shadow(pal),
                        border_radius=12,
                        padding=14,
                        animate_opacity=ft.Animation(300, ft.AnimationCurve.EASE_OUT),
                        animate_scale=ft.Animation(300, ft.AnimationCurve.EASE_OUT_BACK),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=10,
                            controls=[
                                ft.Container(
                                    bgcolor=pal.primary_surface,
                                    padding=10,
                                    border_radius=10,
                                    content=ft.Icon(
                                        icone_mod,
                                        color=pal.primary,
                                        size=22,
                                    ),
                                ),
                                ft.Column(
                                    spacing=3,
                                    expand=True,
                                    controls=[
                                        ft.Row(
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                            controls=[
                                                ft.Text(
                                                    sessao.modalidade,
                                                    size=14,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.text,
                                                    expand=True,
                                                ),
                                                ft.Text(
                                                    sessao.data.strftime("%d/%m %H:%M"),
                                                    size=11,
                                                    color=pal.text_muted,
                                                ),
                                            ],
                                        ),
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Text(
                                                    f"{sessao.distancia_km:g} km • {tempo_str}",
                                                    size=12,
                                                    color=pal.text,
                                                ),
                                                ft.Text(
                                                    pace_badge,
                                                    size=12,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.primary,
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            f"{sessao.calorias_estimadas} kcal • RPE {sessao.percepcao_esforco}/10{detalhes_fc}",
                                            size=11,
                                            color=pal.text_muted,
                                        ),
                                    ],
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                    icon_color=pal.danger,
                                    tooltip="Excluir sessão",
                                    on_click=lambda _, sid=sessao.id: remover_sessao(
                                        sid
                                    ),
                                ),
                            ],
                        ),
                    )
                )

        container_raiz.controls = controles
        if atualizar_pagina:
            page.update()

    renderizar(atualizar_pagina=False)
    return container_raiz
