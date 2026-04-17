import dash
from dash import dcc, html, dash_table, Input, Output, State, callback
import dash_bootstrap_components as dbc
from flask_caching import Cache
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import funcoes as fc

# =====================================================================
#* 1. CONFIGURAÇÃO DO APP E CACHE
# =====================================================================
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.FLATLY])
# server = app.server  # Adicione esta linha! É essencial para o deploy.
app.title = "Análise do banco SQL das URs"

# Configuração do Cache (estamos usando o sistema de arquivos local)
cache = Cache(app.server, config={
    'CACHE_TYPE': 'filesystem',
    'CACHE_DIR': 'cache-directory'
})

TIMEOUT = 3600  # Tempo de cache em segundos (1 hora)

# =====================================================================
#* 2. CARREGAMENTO DE DADOS COM CACHE
# =====================================================================

@cache.memoize(timeout=TIMEOUT)
def get_cached_data():
    """
    Esta função encapsula a chamada pesada ao banco de dados.
    O Dash salvará o resultado e só executará a função novamente após o TIMEOUT.
    """
    print("Carregando dados do banco de dados...") # Para você ver no console quando o cache expirar
    dados = fc.obter_dados_base()
    df_medicoes = dados['medicoes']
    df_curvas = dados['curvas']
    
    # Pré-processamento que você fazia no escopo global
    mapa_nomes = df_medicoes.drop_duplicates('Codigo').set_index('Codigo')['Nome'].to_dict() if not df_medicoes.empty else {}
    
    return {
        'df_medicoes': df_medicoes,
        'df_curvas': df_curvas,
        'mapa_nomes': mapa_nomes
    }

# Para acessar os dados nos callbacks sem carregar o banco toda hora:
def carregar_contexto():
    return get_cached_data()

# =====================================================================
#* 3. LAYOUT
# =====================================================================
app.layout = dbc.Container([
    # Cabeçalho
    dbc.Row([
        dbc.Col(html.Img(src="https://intranet.sgb.gov.br/publique/media/marketing/logosgb_horizontal_original_v2.png", height="50px"), width=2, className="mt-3"),
        dbc.Col(html.H2("Análise e verificação do banco SQL das URs", className="text-center text-primary mt-3"), width=10)
    ]),
    html.Hr(),

    # Filtros Globais
    dbc.Card([
        dbc.CardHeader("Filtros Globais"),
        dbc.CardBody(
            dbc.Row([
                dbc.Col([
                    html.Label("Unidade Regional:"),
                    dcc.Dropdown(id='filtro-ur', options=[], multi=True, placeholder="Selecione ou digite")
                ], width=3),
                dbc.Col([
                    html.Label("Estação:"),
                    dcc.Dropdown(id='filtro-cod', options=[], multi=True, placeholder="Selecione ou digite")
                ], width=3),
                dbc.Col([
                    html.Label("Ano:"),
                    dcc.Dropdown(id='filtro-ano', options=[], multi=True, placeholder="Selecione ou digite")
                ], width=3),
                dbc.Col([
                    html.Label("Mês:"),
                    dcc.Dropdown(id='filtro-mes', options=[], multi=True, placeholder="Selecione ou digite")
                ], width=3),
            ])
        )
    ], className="mb-4"),

    # Métricas
    dbc.Row(id='metrics-container', className="mb-4"),

    # --- TABELA DE MEDIÇÕES (MOVIDA PARA CIMA) ---
    dbc.Card([
        dbc.CardHeader("Tabela de Medições e Desvios"),
        dbc.CardBody([
            dash_table.DataTable(
                id='tabela-medicoes',
                page_size=15,
                sort_action="native",
                style_table={'overflowX': 'auto'},
                style_header={'backgroundColor': 'rgb(230, 230, 230)', 'fontWeight': 'bold'},
                style_data_conditional=[
                    {
                        'if': {'filter_query': '{Desvio} > 20 || {Desvio} < -20', 'column_id': 'Desvio'},
                        'color': 'red', 'fontWeight': 'bold'
                    }
                ]
            )
        ])
    ], className="mb-4"),

    # --- GRÁFICO ---
    # Alertas
    html.Div(id='alert-container'),
    
    dbc.Row([
        # dbc.Col([
            dbc.Card([
                dbc.CardHeader("Curva Chave vs Medições"),
                dbc.CardBody(dcc.Graph(id='grafico-curva'))
            ])
        # ], md=12, lg=7),
    ], className="mb-4"),

    # --- CURVAS ---
    dbc.Row([
        # dbc.Col([
            dbc.Card([
                dbc.CardHeader("Parâmetros das Curvas (Vigência filtrada)"),
                dbc.CardBody(
                    dash_table.DataTable(
                        id='tabela-curvas',
                        page_size=10,
                        style_table={'overflowX': 'auto'},
                        style_header={'backgroundColor': 'rgb(230, 230, 230)', 'fontWeight': 'bold'}
                    )
                )
            ])
        # ], md=12, lg=5)
    ], className="mb-4"),

], fluid=True)

# =====================================================================
#* 4. FUNÇÕES DE APOIO
# =====================================================================
def gerar_pontos_curva(df_curvas_filtrado):
    pontos = []
    df_curvas_ordenado = df_curvas_filtrado.sort_values(['Curva', 'TramoCotaMin'])
    for _, tramo in df_curvas_ordenado.iterrows():
        h_range = np.linspace(tramo['TramoCotaMin'], tramo['TramoCotaMax'], 100)
        q_calc = tramo['CoefA'] * ((np.maximum(h_range/100 - tramo['CoefH0'], 0.001)) ** tramo['CoefN'])
        df_t = pd.DataFrame({'Cota': h_range, 'Vazao': q_calc, 'Curva': tramo['Curva']})
        pontos.append(df_t)
    return pd.concat(pontos) if pontos else pd.DataFrame()

# =====================================================================
#* 5. CALLBACKS
# =====================================================================

# --- CALLBACK 1: RECURSIVIDADE DOS FILTROS ---
@app.callback(
    [Output('filtro-ur', 'options'),
     Output('filtro-cod', 'options'),
     Output('filtro-ano', 'options'),
     Output('filtro-mes', 'options')],
    [Input('filtro-ur', 'value'),
     Input('filtro-cod', 'value'),
     Input('filtro-ano', 'value'),
     Input('filtro-mes', 'value')]
)
def filtrar_opcoes(urs, cods, anos, meses):
    # BUSCA NO CACHE EM VEZ DO BANCO
    contexto = carregar_contexto()
    df_medicoes = contexto['df_medicoes']
    mapa_nomes = contexto['mapa_nomes']
    
    # Criamos 4 dataframes auxiliares para calcular as opções de cada dropdown
    # Para as opções de um filtro, aplicamos os filtros de TODOS OS OUTROS campos
    
    # 1. Opções para UR (baseado em Estação, Ano, Mês)
    dff_ur = df_medicoes.copy()
    if cods: dff_ur = dff_ur[dff_ur['Codigo'].isin(cods)]
    if anos: dff_ur = dff_ur[dff_ur['Ano'].isin(anos)]
    if meses: dff_ur = dff_ur[dff_ur['Mes'].isin(meses)]
    opcoes_ur = [{'label': ur, 'value': ur} for ur in sorted(dff_ur['UR'].dropna().unique())]

    # 2. Opções para Estação (baseado em UR, Ano, Mês)
    dff_cod = df_medicoes.copy()
    if urs: dff_cod = dff_cod[dff_cod['UR'].isin(urs)]
    if anos: dff_cod = dff_cod[dff_cod['Ano'].isin(anos)]
    if meses: dff_cod = dff_cod[dff_cod['Mes'].isin(meses)]
    opcoes_cod = [{'label': f"{c} - {mapa_nomes.get(c, '')}", 'value': c} for c in sorted(dff_cod['Codigo'].unique())]

    # 3. Opções para Ano (baseado em UR, Estação, Mês)
    dff_ano = df_medicoes.copy()
    if urs: dff_ano = dff_ano[dff_ano['UR'].isin(urs)]
    if cods: dff_ano = dff_ano[dff_ano['Codigo'].isin(cods)]
    if meses: dff_ano = dff_ano[dff_ano['Mes'].isin(meses)]
    opcoes_ano = [{'label': str(a), 'value': a} for a in sorted(dff_ano['Ano'].unique(), reverse=True)]

    # 4. Opções para Mês (baseado em UR, Estação, Ano)
    dff_mes = df_medicoes.copy()
    if urs: dff_mes = dff_mes[dff_mes['UR'].isin(urs)]
    if cods: dff_mes = dff_mes[dff_mes['Codigo'].isin(cods)]
    if anos: dff_mes = dff_mes[dff_mes['Ano'].isin(anos)]
    opcoes_mes = [{'label': str(m), 'value': m} for m in sorted(dff_mes['Mes'].unique())]

    return opcoes_ur, opcoes_cod, opcoes_ano, opcoes_mes


# --- CALLBACK 2: ATUALIZAÇÃO DOS COMPONENTES VISUAIS ---
@app.callback(
    [Output('alert-container', 'children'),
     Output('metrics-container', 'children'),
     Output('grafico-curva', 'figure'),
     Output('tabela-curvas', 'data'),
     Output('tabela-curvas', 'columns'),
     Output('tabela-medicoes', 'data'),
     Output('tabela-medicoes', 'columns')],
    [Input('filtro-ur', 'value'),
     Input('filtro-cod', 'value'),
     Input('filtro-ano', 'value'),
     Input('filtro-mes', 'value')]
)
def update_dashboard(urs, cods, anos, meses):
    # BUSCA NO CACHE
    contexto = carregar_contexto()
    dff_med = contexto['df_medicoes']
    dff_curvas = contexto['df_curvas']
    mapa_nomes = contexto['mapa_nomes']

    # Aplicação dos filtros nos dados
    if urs:
        dff_med = dff_med[dff_med['UR'].isin(urs)]
        dff_curvas = dff_curvas[dff_curvas['UR'].isin(urs)]
    if cods:
        dff_med = dff_med[dff_med['Codigo'].isin(cods)]
        dff_curvas = dff_curvas[dff_curvas['Codigo'].isin(cods)]
    if anos:
        dff_med = dff_med[dff_med['Ano'].isin(anos)]
    if meses:
        dff_med = dff_med[dff_med['Mes'].isin(meses)]

    # Lógica do Alerta e Gráfico
    alert = html.Div()
    fig = go.Figure()
    
    if not cods:
        alert = dbc.Alert("⚠️ Selecione uma Estação para visualizar o gráfico da Curva Chave.", color="warning")
    elif len(cods) > 1:
        alert = dbc.Alert(f"❌ Selecione apenas uma estação para a análise gráfica (Selecionadas: {len(cods)}).", color="danger")
    else:
        # Gráfico (Apenas 1 estação)
        if not dff_med.empty:
            fig.add_trace(go.Scatter(
                x=dff_med['Vazao'], y=dff_med['Cota'],
                mode='markers', name='Medições',
                marker=dict(size=10, color=dff_med['Desvio'].abs(), colorscale='Viridis', showscale=True),
                text=dff_med.get('Data', ''),
                customdata=dff_med['Desvio'],
                hovertemplate="<b>Data:</b> %{text}<br><b>Vazão:</b> %{x:.3f}<br><b>Cota:</b> %{y:.0f}<br><b>Desvio:</b> %{customdata:.1f}%<extra></extra>"
            ))
        if not dff_curvas.empty:
            df_linhas = gerar_pontos_curva(dff_curvas)
            for num in df_linhas['Curva'].unique():
                df_c = df_linhas[df_linhas['Curva'] == num]
                fig.add_trace(go.Scatter(x=df_c['Vazao'], y=df_c['Cota'], mode='lines', name=f'Curva {num}'))
        
        fig.update_layout(title={'text': f"Estação: {cods[0]} - {mapa_nomes.get(cods[0], '')}", 'x': 0.5}, template="plotly_white")

    # Métricas
    metrics_row = html.Div()
    if not dff_med.empty:
        metrics_row = dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([html.H6("Total Medições"), html.H3(f"{len(dff_med)}")]), color="light"), width=3),
            dbc.Col(dbc.Card(dbc.CardBody([html.H6("Desvio Médio"), html.H3(f"{dff_med['Desvio'].mean():.2f}%")]), color="light"), width=3),
            dbc.Col(dbc.Card(dbc.CardBody([html.H6("Alertas (> 20%)"), html.H3(f"{len(dff_med[dff_med['Desvio'].abs() > 20])}", className="text-danger")]), color="light"), width=3),
        ])

    # Padrão Brasileiro
    locale_pt_br = {
        'separate_4digits': True,
        'group': '.',           # Separador de milhar
        'decimal': ',',         # Separador decimal
        'grouping': [3],        # Agrupar a cada 3 dígitos
        'symbol': ['', '']      # Substitui o 'currency' que causou o erro
    }

    # 1. Formatação das Colunas da Tabela de Curvas
    dff_med_disp = dff_med.copy()
    dff_curvas_disp = dff_curvas.copy() # Criamos uma cópia para exibição

    # Formatação de Datas: Converte para String no padrão brasileiro
    colunas_data = ['Data', 'ValidadeInicio', 'ValidadeFim']
    for col in colunas_data:
        if col in dff_med_disp.columns:
            dff_med_disp[col] = pd.to_datetime(dff_med_disp[col], errors='coerce').dt.strftime('%d/%m/%Y')
        if col in dff_curvas_disp.columns:
            dff_curvas_disp[col] = pd.to_datetime(dff_curvas_disp[col], errors='coerce').dt.strftime('%d/%m/%Y')

    # CONFIGURAÇÃO DAS COLUNAS - TABELA DE CURVAS
    cols_curvas = []
    for i in ['Curva', 'ValidadeInicio', 'ValidadeFim', 'Tramo', 'CoefA', 'CoefH0', 'CoefN']:
        if i in dff_curvas_disp.columns:
            col_def = {"name": i, "id": i}
            
            # Formata colunas numéricas (Coeficientes)
            if i in ['CoefA', 'CoefH0', 'CoefN']:
                col_def.update({
                    "type": "numeric",
                    "format": {"specifier": ",.4f", "locale": locale_pt_br} # 4 casas decimais
                })
            cols_curvas.append(col_def)

    # 2. Formatação das Colunas da Tabela de Medições
    cols_med = []
    for i in dff_med_disp.columns:
        col_def = {"name": i, "id": i}
        
        # Aplicar formato numérico brasileiro em colunas específicas
        if i in ['Vazao', 'Qcalc', 'Desvio', 'VelMedia']:
            col_def.update({
                "type": "numeric",
                "format": {"specifier": ",.3f", "locale": locale_pt_br}
            })
        if i in ['Cota', 'AreaMolhada', 'Largura', 'Profundidade']:
            col_def.update({
                "type": "numeric",
                "format": {"specifier": ",.1f", "locale": locale_pt_br}
            })
        cols_med.append(col_def)
    
    return alert, metrics_row, fig, dff_curvas_disp.to_dict('records'), cols_curvas, dff_med_disp.to_dict('records'), cols_med

# =====================================================================
#* 6. EXECUÇÃO
# =====================================================================
if __name__ == '__main__':
    app.run(debug=True)
    # app.run(debug=False) # Mude para False ao publicar