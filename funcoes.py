# -*- coding: utf-8 -*-
"""
Funções importantes
"""
#$ Bibliotecas
import os
import pandas as pd
from pathlib import Path

#< ------------------------------------------------------------------------------------------------------------------------------
def obter_dados_base():
    """
    Esta função carrega os dados.
    Ela retorna o dicionário de DataFrames.
    """
    #- Mapeia as chaves aos IDs dos segredos (IDs dos arquivos no Google Drive)
    # Buscamos os IDs das variáveis de ambiente (configuradas no Render)
    # O segundo parâmetro é um fallback caso a variável não exista localmente
    mapeamento_arquivos = {
        'medicoes': os.getenv('ID_MEDICOES', 'ID_RESERVA_LOCAL_MEDICOES'),
        'curvas': os.getenv('ID_CURVAS', 'ID_RESERVA_LOCAL_CURVAS')
    }

    #- mapeamento local
    # mapeamento_arquivos = {
    #     # 'balanceamento': 'balanceamento.csv',
    #     # 'cota': 'cota.csv',
    #     'medicoes': 'medicoes.csv',
    #     # 'outliers': 'outliers.csv',
    #     # 'vazao': 'vazao.csv',
    #     'curvas': 'curvas.csv'
    # }
    
    datasets = {}
    for chave, file_id in mapeamento_arquivos.items():
        try:
            df = carregaCSV_drive(file_id)
            # df = carregaCSV_local(file_id) 

            if df is not None:
                #- 1. Padronização de Colunas
                if 'EstacaoCodigo' in df.columns:
                    df.rename(columns={'EstacaoCodigo': 'Codigo'}, inplace=True)
                
                #- 2. Conversão de datas
                for col in ['Data', 'ValidadeInicio', 'ValidadeFim']:
                    if col in df.columns:
                        df[col] = pd.to_datetime(df[col], format='%Y-%m-%d', errors='coerce')
                
            #- 3. Tratamento de Status
            if 'Status' in df.columns:
                mapa_status = {
                    0: "Em branco",
                    1: "1: Validado",
                    2: "2: * (Estimado)",
                    3: "3: ? (Duvidoso)",
                    4: "4: # (Régua seca)",
                    5: "5: ! (Régua coberta)",
                    6: "6: @ (Rio seco)",
                    7: "7: / (Rio cortado)"
                    }
                #- Converte para numérico (caso venha como string ou float do CSV)
                df['Status'] = pd.to_numeric(df['Status'], errors='coerce')
                
                #- Mapeia os valores e preenche o que sobrar (nulos) com "Em branco"
                df['Status'] = df['Status'].map(mapa_status).fillna("Em branco")

            #- Grava no session_state
            datasets[chave] = df

        except Exception as e:
            print(f"Erro ao carregar {chave}: {e}")

    return datasets

#< ------------------------------------------------------------------------------------------------------------------------------
""" Carrega o arquivo .csv como um DataFrame"""
def carregaCSV_local(csv_file:str)-> pd.DataFrame:
    """ Carrega o arquivo .csv quando estiver usando a pasta local
        - transforma a coluna 'Data' para DateTime
    """
    #- 1. Definimos o diretório base como um objeto Path
    base_dir = Path(r'C:\Users\luis.mello\Documents\Python\Scripts\Projetos_CPRM\CurvaCotaVazao\Resultado\csv')
    
    #- 2. Extraímos apenas o nome do arquivo (caso o usuário passe um caminho relativo)
    # Exemplo: './dados.csv' vira 'dados.csv'
    nome_arquivo = Path(csv_file).name
    
    #- 3. Criamos o caminho completo usando o operador '/' (exclusivo do pathlib)
    caminho_completo = base_dir / nome_arquivo
    
    #- Verificação amigável de erro
    if not caminho_completo.exists():
        raise FileNotFoundError(f"⚠️ O arquivo não foi encontrado em: {caminho_completo}")
    
    # O pandas tentará ler o arquivo do caminho_completo
    df = pd.read_csv(caminho_completo, 
                     sep=';', 
                     header=0,
                     decimal=',',
                     encoding='utf-8',
                     na_values='N/A',
                     )
    
    if df.columns[0] == 'Unnamed: 0':
        df.drop(columns=[df.columns[0]], inplace=True)

    #- Lista de colunas para converter para DateTime
    colunas_data = ['Data', 'ValidadeInicio', 'ValidadeFim']

    #- Conversão de Data
    for col in colunas_data:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], format='%Y-%m-%d', errors='coerce')
        
    return df

#< ------------------------------------------------------------------------------------------------------------------------------
def carregaCSV_drive(file_id):
    """
    Carrega o CSV. Se for um ID do Google Drive, formata a URL.
    """
    url = f'https://drive.google.com/uc?export=download&id={file_id}'

    try:
        df = pd.read_csv(url, 
                     sep=';', 
                     header=0,
                     decimal=',',
                     encoding='utf-8',
                     na_values='N/A',
                     )
        
        if df.columns[0] == 'Unnamed: 0':
            df.drop(columns=[df.columns[0]], inplace=True)

        #+ essa conversão já é feita em obter_dados_base()
        #- Lista de colunas para converter para DateTime
        # colunas_data = ['Data', 'ValidadeInicio', 'ValidadeFim']

        #- Conversão de Data
        # for col in colunas_data:
        #     if col in df.columns:
        #         df[col] = pd.to_datetime(df[col], format='%Y-%m-%d', errors='coerce')

        return df
    
    except Exception as e:
        # st.error(f"Erro ao carregar os dados: {e}")
        print(f"Erro ao carregar os dados: {e}")
        return None

#< ------------------------------------------------------------------------------------------------------------------------------

