# Cognitia installatiehandleiding

Deze handleiding helpt je om `Cognitia` lokaal te installeren en te starten op Windows.

## 1. Vereisten

Zorg dat dit al op je systeem staat:

- Python 3.10 of nieuwer
- `pip` (standaard meegeleverd met Python)
- [Ollama](https://ollama.com/) geïnstalleerd en beschikbaar via terminal

## 2. Project openen

Open een terminal in de projectmap:

```powershell
cd "pad\naar\Cognitia_2"
```

## 3. Virtuele omgeving aanmaken en activeren

### 3.1 Virtuele omgeving maken

```powershell
python -m venv .venv
```

### 3.2 Virtuele omgeving activeren (PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
```

Als je een policy-fout krijgt in PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 4. Python-dependencies installeren

Installeer alle benodigde packages:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

De belangrijkste dependencies zijn:

- `streamlit`
- `PyPDF2`
- `python-docx`
- `numpy`
- `Pillow`
- `openpyxl`

## 5. Ollama instellen

Deze tool verwacht lokaal Ollama op `http://localhost:11434` en gebruikt standaard:

- LLM-model: `llama3`
- Embedding-model: `nomic-embed-text`

### 5.1 Ollama service starten

Start Ollama (indien nog niet actief). Op Windows draait dit meestal als achtergrondservice na installatie.

### 5.2 Benodigde modellen ophalen

```powershell
ollama pull llama3
ollama pull nomic-embed-text
```

Controleer beschikbare modellen:

```powershell
ollama list
```

## 6. (Optioneel) Mappenstructuur voorbereiden

De app zoekt standaard in deze mappen:

- `Wisdom documents`
- `Knowledge claims`

Je kunt ze in de projectmap plaatsen:

```powershell
mkdir "Wisdom documents" -ErrorAction SilentlyContinue
mkdir "Knowledge claims" -ErrorAction SilentlyContinue
```

Voor Knowledge Claims kan optioneel dit Excel-bestand gebruikt worden:

- `Knowledge claims\2025 11 13 kennisclaims_hierarchie.xlsx`

Als dit bestand ontbreekt, gebruikt de app een ingebouwde hiërarchie.

## 7. Applicatie starten

Start de Streamlit-app:

```powershell
streamlit run cognitia.py
```

Na het starten opent meestal automatisch een browservenster. Anders:

- Ga naar `http://localhost:8501`

## 8. Eerste controle

Controleer in de UI:

- Of je de modes ziet: `Chat`, `Document review`, `Knowledge claims`
- Of bovenaan de modellen kloppen (`llama3` en `nomic-embed-text`)
- Of documenten geladen kunnen worden uit de gekozen map

## 9. Veelvoorkomende problemen

### Probleem: `python-docx is not installed`

Oplossing:

```powershell
python -m pip install python-docx
```

### Probleem: Ollama request failed / verbinding met `localhost:11434`

Mogelijke oorzaken:

- Ollama draait niet
- Firewall blokkeert lokaal verkeer
- Ollama is niet correct geïnstalleerd

Acties:

1. Start Ollama opnieuw.
2. Controleer of `ollama list` werkt.
3. Start de app opnieuw.

### Probleem: Embedding response is empty

Oorzaak:

- Embedding-model ontbreekt meestal.

Oplossing:

```powershell
ollama pull nomic-embed-text
```

### Probleem: `ModuleNotFoundError`

Oplossing:

1. Controleer of `.venv` actief is.
2. Installeer dependencies opnieuw:

```powershell
python -m pip install -r requirements.txt
```

### Probleem: Streamlit command niet gevonden

Oplossing:

Gebruik:

```powershell
python -m streamlit run cognitia.py
```

## 10. Updaten van dependencies

Na wijzigingen in `requirements.txt`:

```powershell
python -m pip install -r requirements.txt --upgrade
```

## 11. App stoppen

In de terminal waar Streamlit draait:

- Druk `Ctrl + C`

---

Klaar. Na deze stappen draait `Cognitia` lokaal met Ollama en de juiste Python-packages.
