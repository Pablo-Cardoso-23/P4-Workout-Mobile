from datetime import date, timedelta
from typing import Any, Callable
import webbrowser

import flet as ft

from models.nutrition_models import (
    CheckItemDiario,
    MetaNutricional,
    RegistroDiarioNutri,
    SuplementoEstoque,
)
from services.coach_service import obter_panorama_estoque_suplementos
from services.nutrition_service import (
    TIPOS_MACRO_VALIDOS,
    adicionar_agua,
    adicionar_proteina_avulsa,
    alternar_check_item,
    atualizar_item_checklist,
    atualizar_metas,
    atualizar_suplemento_estoque,
    consumir_suplemento,
    criar_item_checklist,
    criar_loja_suplemento,
    criar_suplemento_estoque,
    excluir_loja_suplemento,
    formatar_rotulo_macro_item,
    listar_estoque_suplementos,
    listar_lojas_suplementos,
    obter_ou_criar_dia,
    reabastecer_suplemento,
    registrar_dose_creatina,
)
from core.security import (
    eh_dominio_oficial_suplemento,
    extrair_dominio_url,
    validar_url_externa_segura,
)
from core.theme import (
    build_card_shadow,
    build_input_border,
    build_logo_p4,
    get_palette,
)



def _formatar_label_data(data_ref: date) -> str:
    hoje = date.today()
    if data_ref == hoje:
        return f"Hoje • {data_ref.strftime('%d/%m')}"
    if data_ref == hoje - timedelta(days=1):
        return f"Ontem • {data_ref.strftime('%d/%m')}"
    return data_ref.strftime("%d/%m/%Y")


def build_nutrition_view(page: ft.Page) -> ft.Control:
    """Constrói a view modular de Nutrição, Hidratação, Estoque por Gramatura e Macros."""
    pal = get_palette(page)
    data_selecionada: date = date.today()
    form_metas_visivel: bool = False
    form_lojas_visivel: bool = False
    form_novo_item_visivel: bool = False
    form_novo_suplemento_visivel: bool = False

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

    url_launcher = ft.UrlLauncher()

    def _disparar_abertura_externa(url_segura: str) -> None:
        async def _disparar_url() -> None:
            try:
                await url_launcher.launch_url(url_segura)
            except Exception:
                try:
                    webbrowser.open(url_segura)
                except Exception as exc:
                    notificar(f"Erro ao abrir link: {exc}", erro=True)

        try:
            if hasattr(page, "run_task"):
                page.run_task(_disparar_url)
            else:
                webbrowser.open(url_segura)
        except Exception:
            try:
                webbrowser.open(url_segura)
            except Exception as exc:
                notificar(f"Nao foi possivel abrir o site: {exc}", erro=True)

    def abrir_url_loja(url: str, confirmado: bool = False) -> None:
        """Valida URL https:// segura e pede confirmacao explicita para dominios fora da allowlist."""
        try:
            url_segura = validar_url_externa_segura(url)
        except ValueError as exc:
            notificar(f"Link bloqueado: {exc}", erro=True)
            return

        if not confirmado and not eh_dominio_oficial_suplemento(url_segura):
            dominio_destino = extrair_dominio_url(url_segura)

            def _confirmar_dominio(_: Any = None) -> None:
                try:
                    page.pop_dialog()
                except Exception:
                    pass
                _disparar_abertura_externa(url_segura)

            dlg_confirmar_link = ft.AlertDialog(
                bgcolor=pal.card,
                shape=ft.RoundedRectangleBorder(
                    radius=14,
                    side=ft.BorderSide(width=1, color=pal.primary_border),
                ),
                title=ft.Text(
                    "Abrir Link Externo?",
                    size=16,
                    weight=ft.FontWeight.BOLD,
                    color=pal.text,
                ),
                content=ft.Text(
                    f"Voce esta prestes a abrir: {dominio_destino} no navegador externo. Deseja continuar?",
                    size=13,
                    color=pal.text_muted,
                ),
                actions=[
                    ft.TextButton(
                        content="Cancelar",
                        on_click=lambda _: page.pop_dialog(),
                    ),
                    ft.FilledButton(
                        content="Continuar",
                        bgcolor=pal.primary,
                        color=pal.on_primary,
                        on_click=_confirmar_dominio,
                    ),
                ],
            )
            page.show_dialog(dlg_confirmar_link)
            return

        _disparar_abertura_externa(url_segura)

    def criar_handler_abrir_url(url_destino: str) -> Callable[[Any], None]:
        """Evita closures em loops for capturando url_destino no escopo dedicado."""
        def _handler(_: Any = None) -> None:
            abrir_url_loja(url_destino)

        return _handler

    tf_meta_prot = ft.TextField(
        label="Meta Proteína (g)",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_meta_agua = ft.TextField(
        label="Meta Água (ml)",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_meta_creatina = ft.TextField(
        label="Doses Creatina",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=110,
    )

    # Controles do modal de Lojas Favoritas
    tf_loja_nome = ft.TextField(
        label="Nome da Loja (ex: Oficial Farma)",
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_loja_url = ft.TextField(
        label="Link / Domínio (ex: gsuplementos.com.br)",
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )

    # Controles do Checklist Diário com Porção (g) e Tipo de Macro
    tf_item_titulo = ft.TextField(
        label="Alimento / Suplemento (ex: Macarrão, Frango, Whey)",
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
    )
    dd_item_categoria = ft.Dropdown(
        label="Categoria",
        value="Refeição",
        border=build_input_border(pal),
        color=pal.text,
        expand=True,
        options=[
            ft.dropdown.Option(key="Refeição", text="Refeição"),
            ft.dropdown.Option(key="Suplemento", text="Suplemento"),
        ],
    )
    tf_item_porcao_g = ft.TextField(
        label="Porção (g)",
        value="150",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=110,
    )
    dd_item_tipo_macro = ft.Dropdown(
        label="Macro Principal",
        value="Proteína",
        border=build_input_border(pal),
        color=pal.text,
        expand=True,
        options=[
            ft.dropdown.Option(key=m, text=m) for m in TIPOS_MACRO_VALIDOS
        ],
    )
    tf_item_valor_macro = ft.TextField(
        label="Qtd Macro (g)",
        value="30",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=120,
    )

    # Controles de Estoque por Gramatura (Peso Total em g + Dose em g)
    tf_sup_nome = ft.TextField(
        label="Nome do Suplemento (ex: Creatina Growth 300g)",
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
    )
    tf_sup_peso_total = ft.TextField(
        label="Peso Total (g)",
        value="300",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        expand=True,
    )
    tf_sup_dose_g = ft.TextField(
        label="Dose (g)",
        value="5",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=95,
    )
    tf_sup_consumo = ft.TextField(
        label="Doses/Dia",
        value="1",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=build_input_border(pal),
        color=pal.text,
        text_size=13,
        width=95,
    )
    dd_sup_loja = ft.Dropdown(
        label="Loja Preferencial de Reposição",
        border=build_input_border(pal),
        color=pal.text,
        expand=True,
    )

    def mudar_dia(delta_dias: int) -> None:
        nonlocal data_selecionada
        nova_data = data_selecionada + timedelta(days=delta_dias)
        if nova_data <= date.today():
            data_selecionada = nova_data
            renderizar(atualizar_pagina=True)

    def alternar_form_metas(meta_atual: MetaNutricional) -> None:
        nonlocal form_metas_visivel
        form_metas_visivel = not form_metas_visivel
        if form_metas_visivel:
            tf_meta_prot.value = f"{meta_atual.meta_proteina_g:g}"
            tf_meta_agua.value = str(meta_atual.meta_agua_ml)
            tf_meta_creatina.value = str(meta_atual.doses_creatina_alvo)
        renderizar(atualizar_pagina=True)

    def alternar_form_lojas(_: Any = None) -> None:
        nonlocal form_lojas_visivel
        form_lojas_visivel = not form_lojas_visivel
        renderizar(atualizar_pagina=True)

    def salvar_nova_loja(_: Any = None) -> None:
        try:
            nova = criar_loja_suplemento(
                nome=tf_loja_nome.value or "",
                url=tf_loja_url.value or "",
            )
            tf_loja_nome.value = ""
            tf_loja_url.value = ""
            notificar(f"Loja '{nova.nome}' salva com sucesso!")
            renderizar(atualizar_pagina=True)
        except Exception as exc:
            notificar(str(exc), erro=True)

    def remover_loja(loja_id: int, nome_loja: str) -> None:
        excluir_loja_suplemento(loja_id)
        notificar(f"Loja '{nome_loja}' removida.")
        renderizar(atualizar_pagina=True)

    def salvar_metas(_: Any = None) -> None:
        nonlocal form_metas_visivel
        try:
            prot = float((tf_meta_prot.value or "160").replace(",", "."))
            agua = int(tf_meta_agua.value or "3500")
            creatina = int(tf_meta_creatina.value or "4")
            atualizar_metas(prot, agua, creatina)
            form_metas_visivel = False
            notificar("Metas nutricionais atualizadas!")
            renderizar(atualizar_pagina=True)
        except ValueError:
            notificar("Informe valores numéricos válidos para as metas.", erro=True)

    def alternar_form_novo_item(_: Any = None) -> None:
        nonlocal form_novo_item_visivel
        form_novo_item_visivel = not form_novo_item_visivel
        renderizar(atualizar_pagina=True)

    def alternar_form_novo_suplemento(_: Any = None) -> None:
        nonlocal form_novo_suplemento_visivel
        form_novo_suplemento_visivel = not form_novo_suplemento_visivel
        renderizar(atualizar_pagina=True)

    def salvar_novo_item(_: Any = None) -> None:
        nonlocal form_novo_item_visivel
        try:
            porcao_v = float((tf_item_porcao_g.value or "100").replace(",", "."))
            macro_v = float((tf_item_valor_macro.value or "0").replace(",", "."))
            tipo_m = dd_item_tipo_macro.value or "Proteína"
            novo = criar_item_checklist(
                titulo=tf_item_titulo.value or "",
                categoria=dd_item_categoria.value or "Refeição",
                quantidade_gramas=porcao_v,
                tipo_macro=tipo_m,
                valor_macro_g=macro_v,
            )
            tf_item_titulo.value = ""
            tf_item_porcao_g.value = "150"
            tf_item_valor_macro.value = "30"
            form_novo_item_visivel = False
            notificar(f"Item '{novo.titulo}' adicionado ao checklist!")
            renderizar(atualizar_pagina=True)
        except Exception as exc:
            notificar(str(exc), erro=True)

    def abrir_dialogo_editar_item_checklist(item_obj: Any) -> None:
        tf_ed_tit = ft.TextField(
            label="Alimento / Suplemento",
            value=str(item_obj.titulo),
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
        )
        dd_ed_cat = ft.Dropdown(
            label="Categoria",
            value=str(item_obj.categoria),
            border=build_input_border(pal),
            color=pal.text,
            expand=True,
            options=[
                ft.dropdown.Option(key="Refeição", text="Refeição"),
                ft.dropdown.Option(key="Suplemento", text="Suplemento"),
            ],
        )
        tf_ed_porcao = ft.TextField(
            label="Porção (g)",
            value=f"{getattr(item_obj, 'quantidade_gramas', 100.0):g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            width=110,
        )
        tipo_atual = str(getattr(item_obj, "tipo_macro", "Proteína") or "Proteína")
        dd_ed_macro = ft.Dropdown(
            label="Macro Principal",
            value=tipo_atual if tipo_atual in TIPOS_MACRO_VALIDOS else "Proteína",
            border=build_input_border(pal),
            color=pal.text,
            expand=True,
            options=[
                ft.dropdown.Option(key=m, text=m) for m in TIPOS_MACRO_VALIDOS
            ],
        )
        val_macro_atual = (
            float(getattr(item_obj, "proteina_g", 0.0) or item_obj.proteina_estimada_g)
            if tipo_atual == "Proteína"
            else float(getattr(item_obj, "carboidrato_g", 0.0) or item_obj.proteina_estimada_g)
        )
        tf_ed_val_macro = ft.TextField(
            label="Qtd Macro (g)",
            value=f"{val_macro_atual:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            width=110,
        )

        def _confirmar_edicao_item(_: Any) -> None:
            try:
                p_val = float((tf_ed_porcao.value or "100").replace(",", "."))
                m_val = float((tf_ed_val_macro.value or "0").replace(",", "."))
                atualizar_item_checklist(
                    item_id=item_obj.id,
                    titulo=tf_ed_tit.value or "",
                    categoria=dd_ed_cat.value or "Refeição",
                    quantidade_gramas=p_val,
                    tipo_macro=dd_ed_macro.value or "Proteína",
                    valor_macro_g=m_val,
                )
                page.pop_dialog()
                notificar("Item do checklist atualizado!")
                renderizar(atualizar_pagina=True)
            except Exception as exc:
                notificar(str(exc), erro=True)

        dlg_ed_item = ft.AlertDialog(
            bgcolor=pal.card,
            shape=ft.RoundedRectangleBorder(
                radius=14, side=ft.BorderSide(width=1, color=pal.primary_border)
            ),
            title=ft.Text(
                "Editar Item do Checklist",
                size=15,
                weight=ft.FontWeight.BOLD,
                color=pal.text,
            ),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    tf_ed_tit,
                    ft.Row(spacing=8, controls=[dd_ed_cat, tf_ed_porcao]),
                    ft.Row(spacing=8, controls=[dd_ed_macro, tf_ed_val_macro]),
                ],
            ),
            actions=[
                ft.TextButton(
                    content="Cancelar",
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.Button(
                    content="Salvar",
                    bgcolor=pal.primary,
                    color=pal.on_primary,
                    on_click=_confirmar_edicao_item,
                ),
            ],
        )
        page.show_dialog(dlg_ed_item)

    def salvar_novo_suplemento(_: Any = None) -> None:
        nonlocal form_novo_suplemento_visivel
        try:
            peso_tot = float((tf_sup_peso_total.value or "300").replace(",", "."))
            dose_g = float((tf_sup_dose_g.value or "5").replace(",", "."))
            uso_dia = float((tf_sup_consumo.value or "1").replace(",", "."))
            lid = int(dd_sup_loja.value) if dd_sup_loja.value else None
            novo = criar_suplemento_estoque(
                nome=tf_sup_nome.value or "",
                unidade="doses",
                peso_total_g=peso_tot,
                dose_padrao_g=dose_g,
                consumo_diario_padrao=uso_dia,
                loja_id=lid,
            )
            tf_sup_nome.value = ""
            form_novo_suplemento_visivel = False
            notificar(
                f"'{novo.nome}' salvo ({peso_tot:g}g • {int(round(peso_tot / dose_g))} doses de {dose_g:g}g)!"
            )
            renderizar(atualizar_pagina=True)
        except Exception as exc:
            notificar(str(exc), erro=True)

    def abrir_dialogo_editar_suplemento(
        sup_obj: SuplementoEstoque, lojas_disp: list[Any]
    ) -> None:
        tf_ed_snome = ft.TextField(
            label="Nome do Suplemento",
            value=sup_obj.nome,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
        )
        tf_ed_ptot = ft.TextField(
            label="Peso Total (g)",
            value=f"{sup_obj.peso_total_g:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            expand=True,
        )
        tf_ed_prest = ft.TextField(
            label="Restante (g)",
            value=f"{sup_obj.peso_restante_g:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            expand=True,
        )
        tf_ed_dose = ft.TextField(
            label="Dose (g)",
            value=f"{sup_obj.dose_padrao_g:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            expand=True,
        )
        tf_ed_uso = ft.TextField(
            label="Doses/Dia",
            value=f"{sup_obj.consumo_diario_padrao:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            border=build_input_border(pal),
            color=pal.text,
            text_size=13,
            expand=True,
        )
        dd_ed_loja = ft.Dropdown(
            label="Loja Preferencial",
            value=str(sup_obj.loja_id or 0),
            border=build_input_border(pal),
            color=pal.text,
            expand=True,
            options=[
                ft.dropdown.Option(key="0", text="Sem loja vinculada"),
                *[
                    ft.dropdown.Option(key=str(lj.id), text=lj.nome)
                    for lj in lojas_disp
                ],
            ],
        )

        def _confirmar_edicao_sup(_: Any) -> None:
            try:
                pt = float((tf_ed_ptot.value or "300").replace(",", "."))
                pr = float((tf_ed_prest.value or "300").replace(",", "."))
                dg = float((tf_ed_dose.value or "5").replace(",", "."))
                ud = float((tf_ed_uso.value or "1").replace(",", "."))
                lid = int(dd_ed_loja.value or "0")
                atualizar_suplemento_estoque(
                    suplemento_id=sup_obj.id,
                    nome=tf_ed_snome.value or "",
                    peso_total_g=pt,
                    peso_restante_g=pr,
                    dose_padrao_g=dg,
                    consumo_diario_padrao=ud,
                    loja_id=lid if lid > 0 else None,
                )
                page.pop_dialog()
                notificar(f"Suplemento '{tf_ed_snome.value}' atualizado!")
                renderizar(atualizar_pagina=True)
            except Exception as exc:
                notificar(str(exc), erro=True)

        dlg_sup = ft.AlertDialog(
            bgcolor=pal.card,
            shape=ft.RoundedRectangleBorder(
                radius=14, side=ft.BorderSide(width=1, color=pal.primary_border)
            ),
            title=ft.Text(
                "Editar Pote de Suplemento",
                size=15,
                weight=ft.FontWeight.BOLD,
                color=pal.text,
            ),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    tf_ed_snome,
                    ft.Row(spacing=8, controls=[tf_ed_ptot, tf_ed_prest]),
                    ft.Row(spacing=8, controls=[tf_ed_dose, tf_ed_uso]),
                    ft.Row(controls=[dd_ed_loja]),
                ],
            ),
            actions=[
                ft.TextButton(
                    content="Cancelar",
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.Button(
                    content="Salvar",
                    bgcolor=pal.primary,
                    color=pal.on_primary,
                    on_click=_confirmar_edicao_sup,
                ),
            ],
        )
        page.show_dialog(dlg_sup)

    def acao_check_item(check_id: int) -> None:
        alternar_check_item(check_id)
        renderizar(atualizar_pagina=True)

    def acao_agua(delta_ml: int) -> None:
        adicionar_agua(data_selecionada, delta_ml)
        renderizar(atualizar_pagina=True)

    def acao_creatina(delta: int) -> None:
        registrar_dose_creatina(data_selecionada, delta)
        renderizar(atualizar_pagina=True)

    def acao_proteina_extra(gramas: float) -> None:
        adicionar_proteina_avulsa(data_selecionada, gramas)
        renderizar(atualizar_pagina=True)

    def acao_consumir_estoque(sup_id: int) -> None:
        consumir_suplemento(sup_id, 1.0)
        renderizar(atualizar_pagina=True)

    def acao_reabastecer_estoque(sup_id: int, nome_sup: str) -> None:
        reabastecer_suplemento(sup_id)
        notificar(f"Estoque de '{nome_sup}' restaurado para 100%!")
        renderizar(atualizar_pagina=True)

    def renderizar(atualizar_pagina: bool = True) -> None:
        dados_dia = obter_ou_criar_dia(data_selecionada)
        registro: RegistroDiarioNutri = dados_dia["registro"]
        checks: list[CheckItemDiario] = dados_dia["checks"]
        proteina_ingerida: float = dados_dia["proteina_ingerida_g"]
        meta: MetaNutricional = dados_dia["meta"]
        estoque_lista = listar_estoque_suplementos()
        panorama_estoque = obter_panorama_estoque_suplementos()
        lojas_cadastradas = listar_lojas_suplementos()

        dd_sup_loja.options = [
            ft.dropdown.Option(key="0", text="Sem loja vinculada"),
            *[
                ft.dropdown.Option(key=str(lj.id), text=lj.nome)
                for lj in lojas_cadastradas
            ],
        ]
        if not dd_sup_loja.value:
            loja_growth = next(
                (lj for lj in lojas_cadastradas if "growth" in lj.nome.lower()),
                lojas_cadastradas[0] if lojas_cadastradas else None,
            )
            dd_sup_loja.value = str(loja_growth.id) if loja_growth else "0"

        prop_proteina = min(
            1.0,
            proteina_ingerida / max(1.0, float(meta.meta_proteina_g)),
        )
        prop_agua = min(
            1.0,
            float(registro.agua_consumida_ml) / max(1.0, float(meta.meta_agua_ml)),
        )
        prop_creatina = min(
            1.0,
            float(registro.creatina_doses_tomadas)
            / max(1.0, float(meta.doses_creatina_alvo)),
        )

        controles: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
                controls=[
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            build_logo_p4(pal),
                            ft.Text(
                                "Nutrição, Hidratação & Suplementos",
                                size=12,
                                color=pal.text_muted,
                            ),
                        ],
                    ),
                    ft.Row(
                        spacing=2,
                        controls=[
                            ft.IconButton(
                                icon=ft.Icons.CHEVRON_LEFT_ROUNDED,
                                icon_color=pal.text,
                                tooltip="Dia anterior",
                                on_click=lambda _: mudar_dia(-1),
                            ),
                            ft.Container(
                                bgcolor=pal.primary_surface,
                                padding=ft.Padding.symmetric(
                                    horizontal=10, vertical=6
                                ),
                                border_radius=8,
                                content=ft.Text(
                                    _formatar_label_data(data_selecionada),
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=pal.primary,
                                ),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.CHEVRON_RIGHT_ROUNDED,
                                icon_color=(
                                    pal.text
                                    if data_selecionada < date.today()
                                    else pal.text_muted
                                ),
                                disabled=data_selecionada >= date.today(),
                                tooltip="Próximo dia",
                                on_click=lambda _: mudar_dia(1),
                            ),
                        ],
                    ),
                ],
            )
        ]

        # Modal / Painel de Lojas Favoritas
        if form_lojas_visivel:
            linhas_lojas: list[ft.Control] = []
            for lj in lojas_cadastradas:
                linhas_lojas.append(
                    ft.Container(
                        bgcolor=pal.surface,
                        border=ft.Border.all(1, pal.border),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Text(
                                            lj.nome,
                                            size=13,
                                            weight=ft.FontWeight.BOLD,
                                            color=pal.text,
                                        ),
                                        ft.Text(
                                            lj.url,
                                            size=11,
                                            color=pal.primary,
                                        ),
                                    ],
                                ),
                                ft.Row(
                                    spacing=4,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                                            icon_color=pal.primary,
                                            tooltip=f"Abrir {lj.nome}",
                                            on_click=criar_handler_abrir_url(lj.url),
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                            icon_color=pal.danger,
                                            tooltip="Remover loja",
                                            on_click=lambda _, lid=lj.id, lnome=lj.nome: remover_loja(
                                                lid, lnome
                                            ),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                )

            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.primary_border),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Row(
                                        spacing=6,
                                        expand=True,
                                        controls=[
                                            ft.Icon(
                                                ft.Icons.STOREFRONT_ROUNDED,
                                                color=pal.primary,
                                                size=20,
                                            ),
                                            ft.Text(
                                                "Lojas Favoritas de Suplementos",
                                                size=15,
                                                weight=ft.FontWeight.BOLD,
                                                color=pal.text,
                                                expand=True,
                                            ),
                                        ],
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.CLOSE_ROUNDED,
                                        icon_color=pal.text_muted,
                                        on_click=alternar_form_lojas,
                                    ),
                                ],
                            ),
                            ft.Column(spacing=6, controls=linhas_lojas),
                            ft.Divider(height=1, color=pal.border),
                            ft.Text(
                                "Adicionar Nova Loja",
                                size=12,
                                weight=ft.FontWeight.BOLD,
                                color=pal.primary,
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[tf_loja_nome, tf_loja_url],
                            ),
                            ft.Button(
                                content="SALVAR LOJA",
                                icon=ft.Icons.ADD_LINK_ROUNDED,
                                bgcolor=pal.primary,
                                color=pal.on_primary,
                                width=float("inf"),
                                style=ft.ButtonStyle(
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=salvar_nova_loja,
                            ),
                        ],
                    ),
                )
            )

        if form_metas_visivel:
            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.primary_border),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        "Configurar Metas Diárias",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=pal.text,
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.CLOSE_ROUNDED,
                                        icon_color=pal.text_muted,
                                        on_click=lambda _: alternar_form_metas(meta),
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[tf_meta_prot, tf_meta_agua, tf_meta_creatina],
                            ),
                            ft.Button(
                                content="SALVAR METAS",
                                icon=ft.Icons.CHECK_ROUNDED,
                                bgcolor=pal.primary,
                                color=pal.on_primary,
                                width=float("inf"),
                                style=ft.ButtonStyle(
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=salvar_metas,
                            ),
                        ],
                    ),
                )
            )

        controles.append(
            ft.Container(
                bgcolor=pal.card,
                border=ft.Border.all(1, pal.primary_border),
                shadow=build_card_shadow(pal),
                border_radius=14,
                padding=16,
                content=ft.Column(
                    spacing=14,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    "METAS & PROGRESSO DIÁRIO",
                                    size=12,
                                    weight=ft.FontWeight.BOLD,
                                    color=pal.text_muted,
                                    expand=True,
                                ),
                                ft.Row(
                                    spacing=4,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.STOREFRONT_ROUNDED,
                                            icon_color=pal.primary,
                                            bgcolor=pal.primary_surface,
                                            icon_size=20,
                                            tooltip="Lojas Favoritas",
                                            on_click=alternar_form_lojas,
                                        ),
                                        ft.IconButton(
                                            icon=ft.Icons.SETTINGS_OUTLINED,
                                            icon_color=pal.primary,
                                            icon_size=20,
                                            tooltip="Editar metas",
                                            on_click=lambda _: alternar_form_metas(
                                                meta
                                            ),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                        ft.Column(
                            spacing=6,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Row(
                                            spacing=6,
                                            controls=[
                                                ft.Icon(
                                                    ft.Icons.BOLT_ROUNDED,
                                                    color=pal.primary,
                                                    size=18,
                                                ),
                                                ft.Text(
                                                    "Proteína",
                                                    size=14,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.text,
                                                ),
                                            ],
                                        ),
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Text(
                                                    f"{proteina_ingerida:.0f} / {meta.meta_proteina_g:.0f} g",
                                                    size=13,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.primary,
                                                ),
                                                ft.OutlinedButton(
                                                    content="+25g",
                                                    on_click=lambda _: acao_proteina_extra(
                                                        25.0
                                                    ),
                                                ),
                                            ],
                                        ),
                                    ],
                                ),
                                ft.ProgressBar(
                                    value=prop_proteina,
                                    color=pal.primary,
                                    bgcolor=pal.border,
                                    bar_height=10,
                                    border_radius=ft.BorderRadius.all(10),
                                ),
                            ],
                        ),
                        ft.Divider(height=1, color=pal.border),
                        ft.Column(
                            spacing=6,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Row(
                                            spacing=6,
                                            controls=[
                                                ft.Icon(
                                                    ft.Icons.WATER_DROP_ROUNDED,
                                                    color=pal.primary,
                                                    size=18,
                                                ),
                                                ft.Text(
                                                    "Hidratação",
                                                    size=14,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.text,
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            f"{registro.agua_consumida_ml} / {meta.meta_agua_ml} ml",
                                            size=13,
                                            weight=ft.FontWeight.BOLD,
                                            color=pal.primary,
                                        ),
                                    ],
                                ),
                                ft.ProgressBar(
                                    value=prop_agua,
                                    color=pal.primary,
                                    bgcolor=pal.border,
                                    bar_height=10,
                                    border_radius=ft.BorderRadius.all(10),
                                ),
                                ft.Row(
                                    spacing=8,
                                    alignment=ft.MainAxisAlignment.END,
                                    controls=[
                                        ft.OutlinedButton(
                                            content="+250ml",
                                            on_click=lambda _: acao_agua(250),
                                        ),
                                        ft.Button(
                                            content="+500ml",
                                            bgcolor=pal.primary,
                                            color=pal.on_primary,
                                            style=ft.ButtonStyle(
                                                shape=ft.RoundedRectangleBorder(
                                                    radius=8
                                                ),
                                            ),
                                            on_click=lambda _: acao_agua(500),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                        ft.Divider(height=1, color=pal.border),
                        ft.Column(
                            spacing=6,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Row(
                                            spacing=6,
                                            controls=[
                                                ft.Icon(
                                                    ft.Icons.SCIENCE_ROUNDED,
                                                    color=pal.primary,
                                                    size=18,
                                                ),
                                                ft.Text(
                                                    "Creatina",
                                                    size=14,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.text,
                                                ),
                                            ],
                                        ),
                                        ft.Row(
                                            spacing=8,
                                            controls=[
                                                ft.Text(
                                                    f"{registro.creatina_doses_tomadas}/{meta.doses_creatina_alvo} doses",
                                                    size=13,
                                                    weight=ft.FontWeight.BOLD,
                                                    color=pal.primary,
                                                ),
                                                ft.Button(
                                                    content="+1 Dose",
                                                    bgcolor=pal.primary,
                                                    color=pal.on_primary,
                                                    style=ft.ButtonStyle(
                                                        shape=ft.RoundedRectangleBorder(
                                                            radius=8
                                                        ),
                                                    ),
                                                    on_click=lambda _: acao_creatina(1),
                                                ),
                                            ],
                                        ),
                                    ],
                                ),
                                ft.ProgressBar(
                                    value=prop_creatina,
                                    color=pal.primary,
                                    bgcolor=pal.border,
                                    bar_height=10,
                                    border_radius=ft.BorderRadius.all(10),
                                ),
                            ],
                        ),
                    ],
                ),
            )
        )

        # Seção Estoque Inteligente de Suplementos (Gramatura & Doses)
        controles.append(
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Text(
                        "ESTOQUE DE SUPLEMENTOS",
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color=pal.text_muted,
                        expand=True,
                    ),
                    ft.OutlinedButton(
                        content="Novo Suplemento",
                        icon=ft.Icons.ADD_ROUNDED,
                        style=ft.ButtonStyle(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        ),
                        on_click=alternar_form_novo_suplemento,
                    ),
                ],
            )
        )

        if form_novo_suplemento_visivel:
            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.primary_border),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        "Cadastrar Pote por Gramatura",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=pal.text,
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.CLOSE_ROUNDED,
                                        icon_color=pal.text_muted,
                                        on_click=alternar_form_novo_suplemento,
                                    ),
                                ],
                            ),
                            tf_sup_nome,
                            ft.Row(
                                spacing=8,
                                controls=[
                                    tf_sup_peso_total,
                                    tf_sup_dose_g,
                                    tf_sup_consumo,
                                ],
                            ),
                            ft.Row(controls=[dd_sup_loja]),
                            ft.Button(
                                content="SALVAR NO ESTOQUE",
                                icon=ft.Icons.CHECK_ROUNDED,
                                bgcolor=pal.primary,
                                color=pal.on_primary,
                                width=float("inf"),
                                style=ft.ButtonStyle(
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=salvar_novo_suplemento,
                            ),
                        ],
                    ),
                )
            )

        if panorama_estoque:
            itens_panorama: list[ft.Control] = []
            for p_item in panorama_estoque:
                status_est = str(p_item.get("status_estoque") or "Estavel")
                if status_est == "Critico":
                    cor_status = pal.danger
                    bg_chip = "#26EF4444"
                elif status_est == "Atencao":
                    cor_status = pal.warning
                    bg_chip = "#26F59E0B"
                else:
                    cor_status = pal.success
                    bg_chip = "#2622C55E"

                perc_val = float(p_item.get("percentual_restante") or 0.0)
                prop_pan = min(1.0, max(0.0, perc_val / 100.0))
                doses_pan = int(p_item.get("doses_restantes") or 0)
                dias_pan = int(p_item.get("dias_autonomia") or 0)
                data_fim_pan = p_item.get("data_prevista_termino")
                texto_fim_pan = (
                    f"Fim: {data_fim_pan}" if data_fim_pan else "Repor agora"
                )

                itens_panorama.append(
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                spacing=8,
                                controls=[
                                    ft.Text(
                                        str(p_item.get("nome") or ""),
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color=pal.text,
                                        max_lines=1,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                        expand=True,
                                    ),
                                    ft.Container(
                                        bgcolor=bg_chip,
                                        padding=ft.Padding.symmetric(
                                            horizontal=8, vertical=2
                                        ),
                                        border_radius=6,
                                        content=ft.Text(
                                            status_est,
                                            size=10,
                                            weight=ft.FontWeight.BOLD,
                                            color=cor_status,
                                        ),
                                    ),
                                ],
                            ),
                            ft.ProgressBar(
                                value=prop_pan,
                                color=cor_status,
                                bgcolor=pal.surface,
                                bar_height=7,
                                border_radius=ft.BorderRadius.all(6),
                            ),
                            ft.Text(
                                f"{perc_val:.0f}% • {doses_pan} doses • ~{dias_pan} dias • {texto_fim_pan}",
                                size=11,
                                color=pal.text_muted,
                            ),
                        ],
                    )
                )

            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.border),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(
                                        ft.Icons.INVENTORY_2_OUTLINED,
                                        color=pal.primary,
                                        size=18,
                                    ),
                                    ft.Text(
                                        "Panorama de Estoque",
                                        size=14,
                                        weight=ft.FontWeight.BOLD,
                                        color=pal.text,
                                        expand=True,
                                    ),
                                ],
                            ),
                            ft.Divider(height=1, color=pal.border),
                            *itens_panorama,
                        ],
                    ),
                )
            )

        for info_sup in estoque_lista:
            sup: SuplementoEstoque = info_sup["suplemento"]
            peso_rest_g: float = info_sup["peso_restante_g"]
            peso_tot_g: float = info_sup["peso_total_g"]
            dose_g: float = info_sup["dose_padrao_g"]
            doses_rest: int = info_sup["doses_restantes"]
            perc: float = info_sup["percentual_restante"]
            prop_sup: float = info_sup["proporcao"]
            dias_rest: int = info_sup["dias_restantes"]
            status: str = info_sup["status_alerta"]
            loja_nome: str | None = info_sup["loja_nome"]
            loja_url: str | None = info_sup["loja_url"]

            if status == "CRITICO":
                cor_barra = pal.danger
                texto_badge = "REPOR URGENTE"
                bg_badge = "#26EF4444"
            elif status == "BAIXO":
                cor_barra = pal.warning
                texto_badge = "ACABANDO"
                bg_badge = "#26F59E0B"
            else:
                cor_barra = pal.primary
                texto_badge = f"~{dias_rest} dias"
                bg_badge = pal.primary_surface

            subtitulo_loja = f" • Loja: {loja_nome}" if loja_nome else ""

            controles_card_sup: list[ft.Control] = [
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Column(
                            spacing=2,
                            expand=True,
                            controls=[
                                ft.Text(
                                    sup.nome,
                                    size=14,
                                    weight=ft.FontWeight.BOLD,
                                    color=pal.text,
                                ),
                                ft.Text(
                                    f"{peso_rest_g:g}g / {peso_tot_g:g}g ({doses_rest} doses de {dose_g:g}g) • {perc:.0f}%{subtitulo_loja}",
                                    size=11,
                                    color=pal.primary,
                                    weight=ft.FontWeight.W_500,
                                ),
                            ],
                        ),
                        ft.Row(
                            spacing=4,
                            controls=[
                                ft.Container(
                                    bgcolor=bg_badge,
                                    padding=ft.Padding.symmetric(
                                        horizontal=8, vertical=4
                                    ),
                                    border_radius=6,
                                    content=ft.Text(
                                        texto_badge,
                                        size=10,
                                        weight=ft.FontWeight.BOLD,
                                        color=cor_barra
                                        if status != "OK"
                                        else pal.primary,
                                    ),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.EDIT_ROUNDED,
                                    icon_color=pal.primary,
                                    icon_size=18,
                                    width=30,
                                    height=30,
                                    tooltip="Editar gramatura e dose",
                                    on_click=lambda _, s_obj=sup: abrir_dialogo_editar_suplemento(
                                        s_obj, lojas_cadastradas
                                    ),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.ProgressBar(
                    value=prop_sup,
                    color=cor_barra,
                    bgcolor=pal.border,
                    bar_height=10,
                    border_radius=ft.BorderRadius.all(10),
                ),
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(
                            f"Uso: {sup.consumo_diario_padrao:g} dose(s)/dia (~{dias_rest} dias restantes)",
                            size=11,
                            color=pal.text_muted,
                            expand=True,
                        ),
                        ft.Row(
                            spacing=6,
                            controls=[
                                ft.OutlinedButton(
                                    content=f"-1 Dose ({dose_g:g}g)",
                                    style=ft.ButtonStyle(
                                        padding=ft.Padding.symmetric(
                                            horizontal=10, vertical=4
                                        ),
                                    ),
                                    on_click=lambda _, sid=sup.id: acao_consumir_estoque(
                                        sid
                                    ),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.REFRESH_ROUNDED,
                                    icon_color=pal.primary,
                                    bgcolor=pal.primary_surface,
                                    tooltip="Reabastecer pote (100%)",
                                    on_click=lambda _, sid=sup.id, snome=sup.nome: acao_reabastecer_estoque(
                                        sid, snome
                                    ),
                                ),
                            ],
                        ),
                    ],
                ),
            ]

            if status in {"BAIXO", "CRITICO"} and loja_nome and loja_url:
                controles_card_sup.append(
                    ft.Button(
                        content=f"Comprar na {loja_nome}",
                        icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                        bgcolor=pal.primary,
                        color=pal.on_primary,
                        width=float("inf"),
                        style=ft.ButtonStyle(
                            shape=ft.RoundedRectangleBorder(radius=8),
                        ),
                        on_click=criar_handler_abrir_url(loja_url),
                    )
                )

            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(
                        1, cor_barra if status != "OK" else pal.border
                    ),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(spacing=8, controls=controles_card_sup),
                )
            )

        # Cabeçalho Checklist Diário
        controles.append(
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Text(
                        "CHECKLIST DIÁRIO (PORÇÕES & MACROS)",
                        size=12,
                        weight=ft.FontWeight.BOLD,
                        color=pal.text_muted,
                        expand=True,
                    ),
                    ft.OutlinedButton(
                        content="Novo Item",
                        icon=ft.Icons.ADD_ROUNDED,
                        style=ft.ButtonStyle(
                            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        ),
                        on_click=alternar_form_novo_item,
                    ),
                ],
            )
        )

        if form_novo_item_visivel:
            controles.append(
                ft.Container(
                    bgcolor=pal.card,
                    border=ft.Border.all(1, pal.primary_border),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=14,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        "Novo Item (Porção & Macronutriente)",
                                        size=15,
                                        weight=ft.FontWeight.BOLD,
                                        color=pal.text,
                                        expand=True,
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.CLOSE_ROUNDED,
                                        icon_color=pal.text_muted,
                                        on_click=alternar_form_novo_item,
                                    ),
                                ],
                            ),
                            tf_item_titulo,
                            ft.Row(
                                spacing=8,
                                controls=[dd_item_categoria, tf_item_porcao_g],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[dd_item_tipo_macro, tf_item_valor_macro],
                            ),
                            ft.Button(
                                content="ADICIONAR AO CHECKLIST",
                                icon=ft.Icons.CHECK_ROUNDED,
                                bgcolor=pal.primary,
                                color=pal.on_primary,
                                width=float("inf"),
                                style=ft.ButtonStyle(
                                    shape=ft.RoundedRectangleBorder(radius=10),
                                ),
                                on_click=salvar_novo_item,
                            ),
                        ],
                    ),
                )
            )

        for chk in checks:
            item = chk.item
            marcado = bool(chk.concluido)
            badge_macro = formatar_rotulo_macro_item(item)

            controles.append(
                ft.Container(
                    bgcolor=pal.primary_surface if marcado else pal.card,
                    border=ft.Border.all(
                        1, pal.primary if marcado else pal.border
                    ),
                    shadow=build_card_shadow(pal),
                    border_radius=12,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=10),
                    scale=1.0,
                    animate=ft.Animation(200, ft.AnimationCurve.EASE_OUT),
                    animate_opacity=ft.Animation(300, ft.AnimationCurve.EASE_OUT),
                    animate_scale=ft.Animation(300, ft.AnimationCurve.EASE_OUT_BACK),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=6,
                        controls=[
                            ft.Row(
                                spacing=6,
                                expand=True,
                                controls=[
                                    ft.Checkbox(
                                        value=marcado,
                                        active_color=pal.primary,
                                        check_color=pal.on_primary,
                                        on_change=lambda _, cid=chk.id: acao_check_item(
                                            cid
                                        ),
                                    ),
                                    ft.Column(
                                        spacing=2,
                                        expand=True,
                                        controls=[
                                            ft.Text(
                                                item.titulo,
                                                size=14,
                                                weight=ft.FontWeight.BOLD,
                                                color=pal.text,
                                            ),
                                            ft.Text(
                                                f"{item.categoria} • {badge_macro}",
                                                size=11,
                                                color=pal.primary,
                                                weight=ft.FontWeight.W_500,
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                            ft.IconButton(
                                icon=ft.Icons.EDIT_ROUNDED,
                                icon_color=pal.primary,
                                icon_size=18,
                                width=30,
                                height=30,
                                tooltip="Editar porção e macronutriente",
                                on_click=lambda _, it_obj=item: abrir_dialogo_editar_item_checklist(
                                    it_obj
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
