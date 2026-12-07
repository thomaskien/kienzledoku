"""Mac memory guidance. All benchmark values and planning budgets are in GiB."""
from installer.options import SERVER_ROLES, local_role

# Per-process LLM RSS on a 32 GiB M4, 32,768 configured tokens, one slot, GP60.
LLM_RSS = {
    'qwen4-q4': 3.44, '9b-q4': 6.64, '9b-q6': 8.30, '27b-q4': 17.16,
    'gemma-e2b-qat-q4': 2.76, 'gemma4-e4b-qat-q4': 5.32, 'gemma12-qat-q4': 7.58,
    'gemma12-q8': 12.83, 'gemma26-qat-q4': 14.26,
}
# M4 Metal smoke tests, one synthetic completion at the catalog context.
# These have shorter prompts than the original GP60 measurements.
SHORT_RUN_RSS = {'bonsai2-27b-ptq1': 6.15, 'qwen4-35b-iq3-xxs': 9.89, 'qwen4-35b-q4-k-m-mtp': 12.26}
M4_PRESSURE_WARNING = {'qwen4-35b-iq3-xxs', 'qwen4-35b-q4-k-m-mtp'}
# Lowest observed system headroom during the corresponding M4 singleton runs.
M4_REMAINING = {'gemma12-q8': 2.74, 'gemma26-qat-q4': 2.55}
# Large-v3: largest observed RSS. Turbo: larger of RSS and physical footprint.
WHISPER = {'large-v3': 3.53, 'turbo-int8': 2.49}
DIAR_BUDGET = 6  # Community-1 peaked at 5.2 GiB footprint on the short M4 recording.
# Planning assumption, not a benchmark result: 4 GiB for macOS and applications
# plus the 4 GiB free headroom kept by the M4 parallel test.
HOST_BUDGET = 8


def gib(value):
    return f'{value:.2f}'.rstrip('0').rstrip('.').replace('.', ',') + ' GiB'


def model_budget_gib(model):
    mid = model['id']
    if mid in LLM_RSS:
        return LLM_RSS[mid]
    first = model['files'][0]['bytes'] / 2**30
    if mid in SHORT_RUN_RSS:
        return max(first, SHORT_RUN_RSS[mid] + 1.5)
    # Unmeasured split GGUF with CPU-mapped embedding shard.
    return first + 1.5


def requirements(cfg, model):
    """Maximum over separate load phases; one LLM, regardless of installed count."""
    whisper = WHISPER[cfg['asr_model']] if local_role(cfg, 'asr') else 0
    diar = DIAR_BUDGET if local_role(cfg, 'diar') else 0
    diar_mode = cfg['diarization_mode']
    # Installed quality levels alternate. The catalog floor is for the whole Mac.
    floor = model['min_ram_gib'] if model else 0
    llm = model_budget_gib(model) if model else 0
    audio_phase = max(whisper, diar) if diar_mode == 'serial' else whisper + diar
    llm_serial = llm + (diar if diar_mode == 'resident' else 0)
    # On a diar job with no ASR role, with_asr may still overlap the resident LLM.
    llm_parallel = llm + whisper + (diar if diar_mode != 'serial' else 0)
    serial = max(floor, HOST_BUDGET + max(audio_phase, llm_serial))
    parallel = max(floor, HOST_BUDGET + max(audio_phase, llm_parallel))
    return round(serial, 2), round(parallel, 2)


def recommendation(cfg, ram, catalog):
    if (cfg.get('mode') not in ('client','combined','server') or cfg.get('server_role') not in SERVER_ROLES
            or cfg.get('memory_mode') not in ('serial','parallel') or cfg.get('asr_model') not in WHISPER
            or cfg.get('diarization_mode') not in ('resident','with_asr','serial') or type(cfg.get('diarization')) is not bool
            or not isinstance(cfg.get('selected_models'), list) or not isinstance(cfg.get('quality_models'), dict)):
        raise ValueError('Die Modellauswahl ist unvollständig.')
    llm = cfg['mode'] != 'client' and local_role(cfg, 'llm')
    asr = cfg['mode'] != 'client' and local_role(cfg, 'asr')
    diar = cfg['mode'] != 'client' and local_role(cfg, 'diar')
    models = [m for m in catalog if llm and m['id'] in cfg['selected_models']]
    active = set(cfg['quality_models'].values())
    if cfg['memory_mode'] == 'parallel' and cfg.get('parallel_model'):
        active = {cfg['parallel_model']}
    parts = []
    if asr:
        parts.append('Whisper Large v3 Turbo 8-Bit · 1,14 GiB RSS, 2,49 GiB Footprint' if cfg['asr_model']=='turbo-int8'
                     else 'Whisper Large v3 · 3,53 GiB RSS')
    if diar:
        parts.append('pyannote Community-1 · 5,2 GiB Footprint im Kurztest, 6 GiB eingeplant')
    rows = []
    for model in models:
        mid = model['id']
        serial, parallel = requirements(cfg, model)
        evidence = ''
        if asr and cfg['asr_model']=='large-v3' and (not diar or cfg['diarization_mode']=='serial'):
            if mid in ('qwen4-q4','9b-q4'):
                evidence = 'LLM und Whisper gemeinsam auf dem M4 mit 32 GiB getestet.'
            elif mid == '9b-q6':
                evidence = 'Paralleltest auf dem M4 mit 32 GiB an der Temperaturgrenze abgebrochen.'
        overlap = asr or diar and cfg['diarization_mode'] != 'serial'
        caution = False
        if mid=='27b-q4' and ram<=32 and asr and cfg['asr_model']=='large-v3':
            caution = True
            evidence = 'Mit Large v3 blieben im Paralleltest auf dem M4 mit 32 GiB nur 3,88 GiB frei.'
        if mid in M4_PRESSURE_WARNING and ram <= 32:
            caution = overlap
            evidence = 'macOS meldete im M4-Einzeltest mit 32 GiB zeitweise erhöhten Speicherdruck.'
        if mid in M4_REMAINING and ram <= 32:
            caution = overlap
            evidence = f'Im Einzeltest auf dem M4 mit 32 GiB blieben {gib(M4_REMAINING[mid])} RAM frei.'
        rows.append(dict(id=mid, label=model['label'], active=mid in active, serial=serial, parallel=parallel,
                         caution=caution, evidence=evidence))
    enabled = [r for r in rows if r['active']]
    if not (asr or diar or llm):
        return dict(heading='Keine lokalen KI-Dienste ausgewählt.', lines=[])
    if llm and not enabled:
        return dict(heading='Für die RAM-Einschätzung ein aktives LLM wählen.', lines=parts)
    audio_serial, audio_parallel = requirements(cfg,None)
    serial = max((r['serial'] for r in enabled), default=audio_serial)
    parallel = max((r['parallel'] for r in enabled), default=audio_parallel)
    if not ram:
        heading = 'RAM des Mac unbekannt. Betriebsart manuell prüfen.'
    elif ram < serial:
        heading = ('Serielle Sprechertrennung empfohlen.' if not enabled
                   else 'RAM-Richtwert überschritten. Sprechertrennung seriell ausführen oder ein kleineres Modell wählen.')
    elif ram < parallel:
        heading = 'Serieller Betrieb empfohlen.'
    elif any(r['caution'] for r in enabled):
        heading = 'Serieller Betrieb wegen geringer Reserve im M4-Test empfohlen.'
    elif len(enabled)==0 or not (asr or diar):
        if asr and diar:
            heading = ('Whisper und Sprechertrennung passen voraussichtlich gemeinsam in den RAM.'
                       if cfg['diarization_mode']!='serial' else 'Whisper und Sprechertrennung laufen nacheinander.')
        else:
            heading = 'Nur ein lokaler Dienst gleichzeitig. Seine RAM-Anforderung ist erfüllt.'
    elif not asr and cfg['diarization_mode']=='serial':
        heading = 'LLM und Sprechertrennung laufen nacheinander.'
    else:
        heading = 'Der RAM reicht voraussichtlich für den Parallelbetrieb.'
    mode = 'parallel' if cfg['memory_mode']=='parallel' else 'seriell'
    if llm and enabled:
        budget = parallel if mode=='parallel' else serial
        lines = [f'{gib(ram)} installiert · Gewählt: {mode} (Planwert {gib(budget)}). '
                 f'Richtwerte: seriell {gib(serial)}, parallel {gib(parallel)}.', *parts]
    else:
        lines = [f'{gib(ram)} installiert · Planwert für die lokalen Dienste: {gib(audio_serial)}.', *parts]
        if asr and diar:
            overlap_budget = HOST_BUDGET + WHISPER[cfg['asr_model']] + DIAR_BUDGET
            message = 'gemeinsam voraussichtlich möglich' if ram >= overlap_budget else 'seriell empfohlen'
            lines.append(f'Whisper und pyannote gemeinsam: {gib(overlap_budget)} eingeplant, {message}.')
    for r in rows:
        verdict = 'seriell empfohlen' if ram < r['parallel'] or r['caution'] else 'parallel voraussichtlich möglich'
        if not (asr or diar and cfg['diarization_mode']!='serial'):
            verdict = 'jeweils ein lokales Modell'
        label = 'aktiv' if r['active'] else 'nur zur Installation ausgewählt'
        lines.append(f"{r['label']} ({label}) · Planwert parallel {gib(r['parallel'])}, {verdict}. {r['evidence']}".rstrip())
    return dict(heading=heading, lines=lines)
