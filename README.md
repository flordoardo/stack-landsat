# 🛰 Stack Landsat
App desktop para empilhamento automático de bandas espectrais de imagens **Landsat 5, 7, 8 e 9**.
Gera arquivos **VRT (Virtual Raster)** — leves e instantâneos — compatíveis com QGIS e qualquer SIG.

---

## Funcionalidades

- Suporte a Landsat 5 (LT05), 7 (LE07), 8 (LC08) e 9 (LC09)
- Busca recursiva em qualquer estrutura de pastas
- Bandas nomeadas com comprimento de onda (visível no QGIS)
- Exclusão automática de bandas termais e cirrus
- Ignora arquivos não-banda (`_QA_PIXEL`, `_ST`, `_TAR` etc.)
- Interface gráfica com log em tempo real
- Ajuda integrada para uso com Google Drive

## Bandas incluídas

| Satélite | Bandas |
|----------|--------|
| Landsat 5 (LT05) | B1, B2, B3, B4, B5, B7 |
| Landsat 7 (LE07) | B1, B2, B3, B4, B5, B7, B8 |
| Landsat 8 (LC08) | B1, B2, B3, B4, B5, B6, B7, B8 |
| Landsat 9 (LC09) | B1, B2, B3, B4, B5, B6, B7, B8 |

---

## Instalação

**1. Clone o repositório:**
```bash
git clone https://github.com/seu-usuario/stack-landsat.git
cd stack-landsat
```

**2. Crie um ambiente virtual:**
```bash
python -m venv venv
venv\Scripts\activate   # Windows
```

**3. Instale as dependências:**
```bash
pip install -r requirements.txt
```

**4. Execute o app:**
```bash
python main.py
```

---

## Testes

O projeto inclui uma suíte de testes unitários que cobre toda a lógica de processamento
sem depender de arquivos raster reais.

```bash
pytest test_processing.py -v
```

---

## Estrutura do projeto

```
stack-landsat/
├── main.py               # App principal (GUI + lógica de processamento)
├── test_processing.py    # Testes unitários (pytest)
├── requirements.txt
└── README.md
```

---

## Gerar executável (.exe)

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name "StackLandsat" main.py
```

O `.exe` ficará em `dist/StackLandsat.exe`.

---

## Uso com Google Drive

Instale o **Google Drive para Desktop** no modo **Espelhar arquivos**.
O Drive aparecerá como uma unidade local (ex: `G:\`) e pode ser
selecionado normalmente no app.

---

## Dependências

- [rasterio](https://rasterio.readthedocs.io/) — leitura de metadados raster
- [pytest](https://pytest.org/) — execução dos testes
- tkinter — interface gráfica (incluso no Python)
- xml.etree.ElementTree — geração do VRT (incluso no Python)

---

## Requisitos

- Python >= 3.10

---

## Licença

MIT
