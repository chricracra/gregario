"""Test di scripts/gregario.py. Nessuna rete, nessun Claude: tutto in una cartella temporanea.
Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gregario.py"
NOW = "2026-12-01T10:00:00"           # martedì


def load_module():
    spec = importlib.util.spec_from_file_location("gregario", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        os.environ["GREGARIO_ROOT"] = self.tmp.name
        os.environ["GREGARIO_NOW"] = NOW
        (self.root / "config").mkdir()
        (self.root / "config" / "blocked-domains.txt").write_text(
            (SCRIPT.parent.parent / "config" / "blocked-domains.txt").read_text(encoding="utf-8"), encoding="utf-8")
        self.g = load_module()

    def tearDown(self):
        for var in ("GREGARIO_ROOT", "GREGARIO_NOW", "GREGARIO_RUN_CMD"):
            os.environ.pop(var, None)
        self.tmp.cleanup()

    def run_cmd(self, *argv, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        old_stdin = None
        if stdin is not None:
            import sys
            old_stdin, sys.stdin = sys.stdin, io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    rc = self.g.main(list(argv))
                except SystemExit as exc:
                    rc = exc.code if isinstance(exc.code, int) else 2
        finally:
            if old_stdin is not None:
                import sys
                sys.stdin = old_stdin
        return rc, out.getvalue(), err.getvalue()


class TestPausaEStato(Base):
    def test_pausa_e_riprendi(self):
        rc, out, _ = self.run_cmd("pause")
        self.assertEqual(rc, 0)
        self.assertIn("in pausa", out)
        self.assertEqual(self.run_cmd("is-paused")[0], 0)
        self.assertIn("già in pausa", self.run_cmd("pause")[1])
        rc, out, _ = self.run_cmd("resume")
        self.assertIn("riattivate", out)
        self.assertEqual(self.run_cmd("is-paused")[0], 1)
        self.assertIn("non erano in pausa", self.run_cmd("resume")[1])

    def test_stato_mostra_la_pausa(self):
        self.assertIn("Routine: attive", self.run_cmd("status")[1])
        self.run_cmd("pause")
        self.assertIn("IN PAUSA", self.run_cmd("status")[1])

    def test_stato_mostra_routine_di_sistema_e_scheduler(self):
        out = self.run_cmd("status")[1]
        self.assertIn("morning", out)
        self.assertIn("mai eseguita", out)
        self.assertIn("Scheduler: non attivo", out)

    def test_registro_toglie_i_token(self):
        fake = "123456789:" + "A" * 35
        self.run_cmd("log-run", "morning", "error", "errore con token " + fake)
        raw = (self.root / ".local" / "state" / "runs.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(fake, raw)
        self.assertIn("<token>", raw)

    def test_stato_mostra_ultimo_esito_e_errori(self):
        self.run_cmd("log-run", "morning", "ok")
        self.assertIn("ultima 01/12 10:00: ok", self.run_cmd("status")[1])
        self.run_cmd("log-run", "morning", "error", "login scaduto")
        out = self.run_cmd("status")[1]
        self.assertIn("ERRORE (login scaduto)", out)
        self.assertIn("Ultimi errori:", out)

    def test_stato_mostra_al_massimo_tre_errori(self):
        for i in range(5):
            self.run_cmd("log-run", "morning", "error", "errore numero %d" % i)
        out = self.run_cmd("status")[1]
        self.assertIn("errore numero 4", out)
        self.assertNotIn("errore numero 1", out.split("Ultimi errori:")[1])

    def test_in_esecuzione_adesso(self):
        self.run_cmd("running", "start", "morning")
        self.assertIn("In esecuzione adesso: morning", self.run_cmd("status")[1])
        self.run_cmd("running", "stop")
        self.assertNotIn("In esecuzione adesso", self.run_cmd("status")[1])

    def test_processo_morto_non_risulta_in_esecuzione(self):
        state = self.root / ".local" / "state"
        state.mkdir(parents=True)
        (state / "running.json").write_text(json.dumps({"routine": "x", "pid": 999999, "since": NOW}))
        self.assertNotIn("In esecuzione adesso", self.run_cmd("status")[1])

    def test_il_registro_resta_piccolo(self):
        for i in range(1100):
            self.g.log_run("morning", "ok")
        lines = (self.root / ".local" / "state" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lines), 1000)


class TestMemoria(Base):
    def add(self, text):
        return self.run_cmd("memory", "add", text)

    def test_ciclo_aggiungi_elenca_dimentica(self):
        rc, out, _ = self.add("Preferisco risposte brevi")
        self.assertEqual(rc, 0)
        self.assertIn("Salvato [m1]", out)
        self.add("Studio a Roma")
        listing = self.run_cmd("memory", "list")[1]
        self.assertIn("[m1] Preferisco risposte brevi", listing)
        self.assertIn("[m2] Studio a Roma", listing)
        rc, out, _ = self.run_cmd("memory", "forget", "m1")
        self.assertEqual(rc, 0)
        self.assertIn("Dimenticato [m1]", out)
        self.assertNotIn("Preferisco", self.run_cmd("memory", "list")[1])
        self.assertIn("Salvato [m3]", self.add("Vivo vicino al mare")[1])    # gli id non si riusano

    def test_duplicato(self):
        self.add("Studio a Roma")
        self.assertIn("già", self.add("studio a roma")[1])
        self.assertEqual(self.run_cmd("memory", "list")[1].count("[m"), 1)

    def test_cerca_con_piu_parole(self):
        self.add("Studio ingegneria a Roma")
        self.add("Lavoro il sabato mattina")
        rc, out, _ = self.run_cmd("memory", "find", "roma ingegneria")
        self.assertEqual(rc, 0)
        self.assertIn("ingegneria", out)
        self.assertNotIn("sabato", out)
        self.assertEqual(self.run_cmd("memory", "find", "inesistente")[0], 1)
        # anche con le parole separate, senza virgolette
        rc, out, _ = self.run_cmd("memory", "find", "roma", "ingegneria")
        self.assertEqual(rc, 0)
        self.assertIn("ingegneria", out)

    def test_rifiuta_dati_sensibili(self):
        sensibili = [
            "la mia password del wifi è casa1234",
            "il mio IBAN è IT60X0542811101000000123456",
            "carta 4111 1111 1111 1111 scadenza 12/30",
            "codice fiscale RSSMRA85T10A562S",
            "token 123456789:" + "A" * 35,
            "chiave abcdefghijklmnopqrstuvwxyz0123456789ABCDEF",
        ]
        for testo in sensibili:
            rc, _, err = self.add(testo)
            self.assertEqual(rc, 2, testo)
            self.assertIn("Non salvo", err)
        self.assertIn("vuota", self.run_cmd("memory", "list")[1])

    def test_accetta_frasi_normali(self):
        self.assertEqual(self.add("Mi chiamo Anna e preferisco il caffè senza zucchero")[0], 0)

    def test_lunghezza(self):
        self.assertEqual(self.add("ab")[0], 2)
        self.assertEqual(self.add("x " * 200)[0], 2)

    def test_limite_di_voci(self):
        for i in range(100):
            self.assertEqual(self.add("voce numero %d" % i)[0], 0)
        rc, _, err = self.add("una di troppo")
        self.assertEqual(rc, 2)
        self.assertIn("piena", err)

    def test_conserva_il_testo_scritto_a_mano(self):
        path = self.root / ".local" / "memoria.md"
        path.parent.mkdir(parents=True)
        path.write_text("# Titolo mio\n\nNota scritta a mano.\n", encoding="utf-8")
        self.add("Studio a Roma")
        self.run_cmd("memory", "forget", "1")
        content = path.read_text(encoding="utf-8")
        self.assertIn("Nota scritta a mano.", content)
        self.assertNotIn("Studio a Roma", content)

    def test_dimentica_voce_inesistente(self):
        rc, _, err = self.run_cmd("memory", "forget", "m9")
        self.assertEqual(rc, 1)
        self.assertIn("Non esiste", err)

    def test_stato_conta_le_voci(self):
        self.add("Studio a Roma")
        self.assertIn("Memoria: 1 voci", self.run_cmd("status")[1])


class TestSkill(Base):
    BODY = "1. Apri la pagina del corso.\n2. Leggi le novità.\n3. Riassumile in tre righe."

    def save(self, name="riepilogo-corso", description="Riassume le novità del corso in tre righe", body=None, *extra):
        return self.run_cmd("skill", "save", name, "--description", description, *extra,
                            stdin=self.BODY if body is None else body)

    def skill_file(self, name="riepilogo-corso"):
        return self.root / ".claude" / "skills" / ("u-" + name) / "SKILL.md"

    def test_salva_elenca_mostra_cancella(self):
        rc, out, _ = self.save()
        self.assertEqual(rc, 0)
        self.assertIn("salvata", out)
        content = self.skill_file().read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\nname: u-riepilogo-corso\ndescription: Riassume"))
        self.assertIn("Valgono sempre le regole di CLAUDE.md", content)
        self.assertIn("• riepilogo-corso - Riassume", self.run_cmd("skill", "list")[1])
        self.assertIn("1. Apri la pagina", self.run_cmd("skill", "show", "riepilogo-corso")[1])
        self.assertIn("Skill insegnate: 1", self.run_cmd("status")[1])
        rc, out, _ = self.run_cmd("skill", "remove", "riepilogo-corso")
        self.assertEqual(rc, 0)
        self.assertFalse(self.skill_file().parent.exists())
        self.assertIn("Nessuna procedura", self.run_cmd("skill", "list")[1])

    def test_nome_non_valido(self):
        for name in ("Maiuscole", "../fuga", "a", "con spazio"):
            rc, _, err = self.save(name=name)
            self.assertEqual(rc, 2, name)
            self.assertIn("Nome non valido", err)
        # un nome che inizia con "-" lo respinge già l'analisi degli argomenti: non salva comunque nulla
        self.assertEqual(self.save(name="-inizio")[0], 2)
        self.assertFalse((self.root / ".claude").exists())

    def test_non_sovrascrive_senza_replace(self):
        self.save()
        rc, _, err = self.save(body="Un testo diverso ma abbastanza lungo.")
        self.assertEqual(rc, 2)
        self.assertIn("--replace", err)
        self.assertIn("1. Apri la pagina", self.skill_file().read_text(encoding="utf-8"))
        rc, out, _ = self.save("riepilogo-corso", "Riassume le novità del corso in tre righe",
                               "Un testo diverso ma abbastanza lungo.", "--replace")
        self.assertEqual(rc, 0)
        self.assertIn("aggiornata", out)

    def test_rifiuta_dati_sensibili(self):
        rc, _, err = self.save(body="1. Accedi con la password casa1234 al sito.\n2. Leggi le novità del corso.")
        self.assertEqual(rc, 2)
        self.assertIn("Non salvo", err)
        self.assertFalse(self.skill_file().exists())

    def test_limiti_di_testo_e_descrizione(self):
        self.assertEqual(self.save(body="troppo corto")[0], 2)
        self.assertEqual(self.save(body="x" * 6001)[0], 2)
        self.assertEqual(self.save(description="corta")[0], 2)

    def test_limite_di_procedure(self):
        for i in range(30):
            self.assertEqual(self.save(name="proc-%d" % i)[0], 0)
        rc, _, err = self.save(name="una-di-troppo")
        self.assertEqual(rc, 2)
        self.assertIn("già 30", err)

    def test_cancella_inesistente(self):
        self.assertEqual(self.run_cmd("skill", "remove", "non-esiste")[0], 1)

    def test_le_skill_personali_sono_ignorate_da_git(self):
        gitignore = (Path(__file__).resolve().parent.parent / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".claude/skills/u-*/", gitignore)


class TestPianificazione(Base):
    def parse(self, text):
        return self.g.parse_schedule(text)

    def test_formati_validi_e_testo_normalizzato(self):
        self.assertEqual(self.g.schedule_text(self.parse("daily 8:30")), "daily 08:30")
        self.assertEqual(self.g.schedule_text(self.parse("weekly lun,gio 09:00")), "weekly mon,thu 09:00")
        self.assertEqual(self.g.schedule_text(self.parse("monthly 1 09:00")), "monthly 1 09:00")
        self.assertEqual(self.g.schedule_text(self.parse("hourly :15")), "hourly 15")

    def test_descrizione_in_italiano(self):
        self.assertEqual(self.g.schedule_it(self.parse("daily 08:30")), "ogni giorno alle 08:30")
        self.assertEqual(self.g.schedule_it(self.parse("weekly mon,thu 09:00")), "ogni lunedì e giovedì alle 09:00")
        self.assertEqual(self.g.schedule_it(self.parse("weekly sun 20:00")), "ogni domenica alle 20:00")
        self.assertEqual(self.g.schedule_it(self.parse("monthly 1 09:00")), "il giorno 1 di ogni mese alle 09:00")
        self.assertEqual(self.g.schedule_it(self.parse("hourly 15")), "ogni ora al minuto 15")

    def test_formati_non_validi(self):
        for bad in ("", "every 5 minutes", "daily 25:00", "daily 8", "weekly xyz 09:00", "weekly mon,mon 09:00",
                    "monthly 31 09:00", "monthly 0 09:00", "hourly 61", "hourly", "*/5 * * * *", "daily 08:30 extra"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.parse(bad)

    def test_nessuna_pianificazione_piu_frequente_di_una_all_ora(self):
        # i formati ammessi producono al massimo un'esecuzione ogni ora
        p = self.parse("hourly 15")
        day = self.g.dt.date(2026, 12, 1)
        times = self.g.day_candidates(p, day)
        self.assertEqual(len(times), 24)
        gaps = {(b - a).total_seconds() for a, b in zip(times, times[1:])}
        self.assertEqual(gaps, {3600})

    def test_ultima_e_prossima_esecuzione(self):
        now = self.g.now()                                    # martedì 1/12/2026 10:00
        casi = {
            "daily 08:30": ("2026-12-01T08:30:00", "2026-12-02T08:30:00"),
            "weekly mon 09:00": ("2026-11-30T09:00:00", "2026-12-07T09:00:00"),
            "monthly 1 09:00": ("2026-12-01T09:00:00", "2027-01-01T09:00:00"),
            "hourly 15": ("2026-12-01T09:15:00", "2026-12-01T10:15:00"),
        }
        for text, (prev, nxt) in casi.items():
            with self.subTest(text=text):
                p = self.parse(text)
                self.assertEqual(self.g.last_occurrence(p, now).isoformat(), prev)
                self.assertEqual(self.g.next_occurrence(p, now).isoformat(), nxt)


class TestRoutine(Base):
    PROMPT = "Cerca sul web annunci di lavoro part-time e riassumili con i link."

    def add(self, ident="annunci", schedule="daily 08:30", description="Annunci di lavoro", prompt=None, *extra, action="add"):
        return self.run_cmd("routines", action, ident, "--schedule", schedule, "--description", description, *extra,
                            stdin=self.PROMPT if prompt is None else prompt)

    def test_crea_elenca_mostra_cancella(self):
        rc, out, _ = self.add(*(), **{})
        self.assertEqual(rc, 0)
        self.assertIn("Routine creata: annunci", out)
        self.assertIn("Prossima esecuzione: 02/12 08:30", out)
        self.assertIn("• annunci - ogni giorno alle 08:30", self.run_cmd("routines", "list")[1])
        shown = self.run_cmd("routines", "show", "annunci")[1]
        self.assertIn("Cerca sul web", shown)
        self.assertIn("annunci", self.run_cmd("status")[1])
        self.assertIn("Routine create da te: 1 attive su 5", self.run_cmd("status")[1])
        self.assertEqual(self.run_cmd("routines", "remove", "annunci")[0], 0)
        self.assertIn("Nessuna routine", self.run_cmd("routines", "list")[1])

    def test_anteprima_non_salva(self):
        rc, out, _ = self.add(action="preview")
        self.assertEqual(rc, 0)
        self.assertIn("Anteprima (non ancora creata)", out)
        self.assertIn("Nessuna routine", self.run_cmd("routines", "list")[1])

    def test_strumenti(self):
        self.assertEqual(self.add("a-uno", "daily 08:30", "con ricerca web", None, "--tools", "WebSearch")[0], 0)
        rc, _, err = self.add("a-due", "daily 08:30", "con altro strumento", None, "--tools", "Bash")
        self.assertEqual(rc, 2)
        self.assertIn("Strumento non ammesso", err)
        self.assertEqual(self.g.get_routine("a-uno")["tools"], ["WebSearch"])
        self.assertEqual(self.g.get_routine("a-uno")["enabled"], True)

    def test_massimo_cinque_attive(self):
        for i in range(5):
            self.assertEqual(self.add("r%d" % i, "daily 0%d:00" % (i + 1), "routine numero %d" % i)[0], 0)
        rc, _, err = self.add("sesta", "daily 09:00", "una di troppo")
        self.assertEqual(rc, 2)
        self.assertIn("massimo 5", err)
        self.assertEqual(self.run_cmd("routines", "disable", "r0")[0], 0)
        self.assertEqual(self.add("sesta", "daily 09:00", "una di troppo")[0], 0)
        rc, _, err = self.run_cmd("routines", "enable", "r0")
        self.assertEqual(rc, 2)
        self.assertIn("massimo 5", err)

    def test_rifiuti(self):
        casi = [
            (dict(ident="Maiuscole"), "Nome non valido"),
            (dict(ident="morning"), "riservato"),
            (dict(schedule="every 5 minutes"), "Pianificazione non valida"),
            (dict(schedule="hourly 70"), "Minuto non valido"),
            (dict(description="no"), "descrizione"),
            (dict(prompt="corto"), "lungo da"),
            (dict(prompt="Accedi con la password casa1234 e leggi la posta."), "Non salvo"),
            (dict(prompt="Vai su https://www.linkedin.com/jobs e riassumi gli annunci."), "non ammesso"),
            (dict(prompt="Apri https://it.indeed.com/lavoro e riassumi."), "non ammesso"),
        ]
        for kwargs, expected in casi:
            with self.subTest(kwargs=kwargs):
                rc, _, err = self.add(**kwargs)
                self.assertEqual(rc, 2)
                self.assertIn(expected, err)
        self.assertIn("Nessuna routine", self.run_cmd("routines", "list")[1])

    def test_il_nome_non_si_riusa_senza_edit(self):
        self.add()
        rc, _, err = self.add()
        self.assertEqual(rc, 2)
        self.assertIn("edit", err)

    def test_modifica(self):
        self.add()
        rc, out, _ = self.run_cmd("routines", "edit", "annunci", "--schedule", "weekly mon 09:00")
        self.assertEqual(rc, 0)
        self.assertIn("Routine aggiornata", out)
        self.assertIn("ogni lunedì alle 09:00", out)
        rc, _, _ = self.run_cmd("routines", "edit", "annunci", "--prompt-stdin", stdin="Un nuovo testo abbastanza lungo.")
        self.assertEqual(rc, 0)
        self.assertEqual(self.g.get_routine("annunci")["prompt"], "Un nuovo testo abbastanza lungo.")
        self.assertEqual(self.run_cmd("routines", "edit", "annunci", "--schedule", "sempre")[0], 2)
        self.assertEqual(self.run_cmd("routines", "edit", "inesistente", "--schedule", "daily 09:00")[0], 1)

    def test_testo_della_routine_con_le_regole(self):
        self.add()
        rc, out, _ = self.run_cmd("routine-meta", "annunci", "prompt")
        self.assertEqual(rc, 0)
        self.assertIn("routine automatica", out)
        self.assertIn("non cercare né citare LinkedIn, Indeed", out)
        self.assertIn(self.PROMPT, out)
        self.assertEqual(self.run_cmd("routine-meta", "annunci", "tools")[1].strip(), "")
        self.assertEqual(self.run_cmd("routine-meta", "inesistente", "prompt")[0], 1)


class TestScheduler(Base):
    def setUp(self):
        super().setUp()
        self.calls = self.root / "chiamate.txt"
        stub = self.root / "stub.sh"
        stub.write_text('#!/bin/sh\necho "$1" >> "%s"\nexit ${STUB_EXIT:-0}\n' % self.calls, encoding="utf-8")
        stub.chmod(0o755)
        os.environ["GREGARIO_RUN_CMD"] = str(stub)

    def chiamate(self):
        return self.calls.read_text(encoding="utf-8").split() if self.calls.exists() else []

    def at(self, iso):
        os.environ["GREGARIO_NOW"] = iso
        return self.run_cmd("tick")

    def add(self, ident="r1", schedule="daily 11:00"):
        return self.run_cmd("routines", "add", ident, "--schedule", schedule, "--description", "prova routine",
                            stdin="Un testo di prova abbastanza lungo.")

    def test_una_routine_nuova_non_parte_per_un_orario_passato(self):
        self.add(schedule="daily 08:30")                  # creata alle 10:00: le 08:30 sono già passate
        self.at("2026-12-01T10:05:00")
        self.assertEqual(self.chiamate(), [])

    def test_parte_una_sola_volta_per_ogni_orario(self):
        self.add()
        self.at("2026-12-01T10:30:00")
        self.assertEqual(self.chiamate(), [])
        self.at("2026-12-01T11:05:00")
        self.assertEqual(self.chiamate(), ["r1"])
        self.at("2026-12-01T11:10:00")
        self.at("2026-12-01T12:00:00")
        self.assertEqual(self.chiamate(), ["r1"])
        self.at("2026-12-02T11:05:00")
        self.assertEqual(self.chiamate(), ["r1", "r1"])

    def test_recupera_un_ritardo_entro_tre_ore_ma_non_oltre(self):
        self.add()
        self.at("2026-12-01T13:30:00")                    # 2 h 30 dopo le 11:00: parte
        self.assertEqual(self.chiamate(), ["r1"])
        self.add("r2", "daily 12:00")
        self.at("2026-12-02T15:30:00")                    # il giorno dopo, 4 h 30 e 3 h 30 di ritardo: troppo tardi per entrambe
        self.assertEqual(self.chiamate(), ["r1"])

    def test_in_pausa_non_parte_e_non_recupera_dopo(self):
        self.add()
        self.run_cmd("pause")
        self.at("2026-12-01T11:05:00")
        self.assertEqual(self.chiamate(), [])
        self.assertIn("saltata (in pausa)", self.run_cmd("status")[1])
        self.run_cmd("resume")
        self.at("2026-12-01T11:10:00")
        self.assertEqual(self.chiamate(), [])             # l'orario saltato non viene recuperato
        self.at("2026-12-02T11:05:00")
        self.assertEqual(self.chiamate(), ["r1"])

    def test_routine_disattivata_non_parte_e_riattivata_non_recupera(self):
        self.add()
        self.run_cmd("routines", "disable", "r1")
        self.at("2026-12-01T11:05:00")
        self.assertEqual(self.chiamate(), [])
        os.environ["GREGARIO_NOW"] = "2026-12-01T11:30:00"
        self.run_cmd("routines", "enable", "r1")
        self.at("2026-12-01T11:35:00")
        self.assertEqual(self.chiamate(), [])             # le 11:00 erano passate prima della riattivazione
        self.at("2026-12-02T11:05:00")
        self.assertEqual(self.chiamate(), ["r1"])

    def test_oraria_una_volta_per_ora(self):
        self.add(schedule="hourly 15")
        self.at("2026-12-01T10:20:00")
        self.at("2026-12-01T10:25:00")
        self.assertEqual(self.chiamate(), ["r1"])
        self.at("2026-12-01T11:20:00")
        self.assertEqual(self.chiamate(), ["r1", "r1"])
        self.at("2026-12-01T12:30:00")                    # 15 minuti dopo le 12:15: entro la tolleranza di 50 minuti
        self.assertEqual(self.chiamate(), ["r1", "r1", "r1"])

    def test_piu_routine_nello_stesso_controllo(self):
        self.add("ra", "daily 11:00")
        self.add("rb", "daily 11:00")
        self.at("2026-12-01T11:05:00")
        self.assertEqual(sorted(self.chiamate()), ["ra", "rb"])

    def test_errore_della_routine_viene_registrato(self):
        self.add()
        os.environ["STUB_EXIT"] = "3"
        try:
            self.at("2026-12-01T11:05:00")
        finally:
            os.environ.pop("STUB_EXIT")
        out = self.run_cmd("status")[1]
        self.assertIn("ERRORE (uscita con codice 3)", out)
        self.at("2026-12-01T11:10:00")
        self.assertEqual(self.chiamate(), ["r1"])         # non ritenta lo stesso orario

    def test_il_controllo_lascia_traccia(self):
        self.at("2026-12-01T10:05:00")
        self.assertIn("Scheduler: ultimo controllo", self.run_cmd("status")[1])


class TestFiltroSiti(Base):
    def filtra(self, text):
        return self.run_cmd("filter-output", stdin=text)[1].strip()

    def test_toglie_le_righe_con_siti_non_ammessi(self):
        text = ("Barista part-time - https://www.example-lavoro.it/barista\n"
                "Cameriere sabato - https://it.indeed.com/viewjob?jk=1\n"
                "Commesso - https://www.linkedin.com/jobs/view/2\n"
                "Fonte: Indeed, annuncio di magazzino\n"
                "Cassiere - https://negozio.it/lavora-con-noi")
        out = self.filtra(text)
        self.assertIn("Barista part-time", out)
        self.assertIn("Cassiere", out)
        for vietato in ("indeed", "linkedin", "Indeed"):
            self.assertNotIn(vietato, out)

    def test_tutto_scartato_da_un_messaggio_chiaro(self):
        out = self.filtra("https://www.linkedin.com/jobs/1\nhttps://it.indeed.com/2")
        self.assertIn("Nessun risultato utile", out)
        self.assertIn("2 righe", out)

    def test_un_sito_simile_non_viene_scartato(self):
        out = self.filtra("Offerta - https://www.notlinkedin.example.org/job")
        self.assertIn("Offerta", out)


if __name__ == "__main__":
    unittest.main()
