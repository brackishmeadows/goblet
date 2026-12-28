"""Addressable evidence outside the hot Goblet theory.

The archive is not a world oracle. Recording a fact and learning it are
different writes. Reading warms only an observer's relevant evidence.
The ordinary signed, open-world Theory computes the actual proof.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
import json
import sqlite3
from .propositions import Atom, Rule, Theory, Proof, _questions, evaluate_press, matches, _rule_vocabulary, ReasoningOperations

FORMAT = 1


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _atom(a):
    return [a.predicate, list(a.args), bool(a.negative)]


def _read_atom(row):
    return Atom(row[0], tuple(row[1]), bool(row[2]))


def _rule(r):
    return [r.name, [_atom(a) for a in r.premises], _atom(r.conclusion),
            r.kind, [_atom(a) for a in r.unless]]


def _read_rule(row):
    return Rule(row[0], tuple(map(_read_atom, row[1])), _read_atom(row[2]),
                row[3], tuple(map(_read_atom, row[4])))


@dataclass(frozen=True)
class Evidence:
    id: int
    statement: Atom
    original_source: str | None
    origin: str | None
    event: str | None
    recorded: int | None
    learned: int
    source: str
    method: str


@dataclass(frozen=True)
class Pattern:
    """A signed predicate with some fixed argument positions.

    Unbound variables are conservative wildcards: equality, joins and
    exceptions are still decided by the existing exact inference engine.
    """
    predicate: str
    negative: bool
    args: tuple[str | None, ...]

    @classmethod
    def of(cls, atom, bindings=None):
        bindings=bindings or {}
        return cls(atom.predicate,atom.negative,tuple(
            bindings.get(a) if a.startswith("?") else a for a in atom.args))

    @property
    def signature(self):
        return self.predicate,self.negative,len(self.args)

    def opposite(self):
        return Pattern(self.predicate,not self.negative,self.args)

    def subsumes(self, other):
        return self.signature==other.signature and all(
            a is None or a==b for a,b in zip(self.args,other.args))


class FieldLimitExceeded(RuntimeError):
    """The relevant field could not be safely warmed within the chosen budget."""


def dependency_field(questions, rules, *, max_patterns=4096, allow_patterns=False):
    """Conservative backward demand propagation, with cyclic rules.

    Ground arguments flow from a question to applicable rule heads and
    premises. Existential joins can widen the field, never cut a potential
    proof. Explicit exceptions are direct evidence, not inferred rules.
    """
    rules=list(rules)
    heads={}
    for i,r in enumerate(rules):
        p=Pattern.of(r.conclusion)
        heads.setdefault(p.signature,[]).append((i,r))
    demands=[]; direct=[]; used=set()
    def add(queue,p):
        if not any(q.subsumes(p) for q in queue):
            if len(demands)+len(direct)>=max_patterns:
                raise FieldLimitExceeded("dependency field exceeded its pattern budget")
            queue.append(p)
    for q in questions:
        if q.variables and not allow_patterns:raise ValueError("archive questions must be ground")
        add(demands,Pattern.of(q));add(demands,Pattern.of(q.opposite()))
    k=0
    while k<len(demands):
        p=demands[k];k+=1
        for i,r in heads.get(p.signature,[]):
            b={};valid=True
            for head,value in zip(r.conclusion.args,p.args):
                if value is None:continue
                if head.startswith("?"):
                    if head in b and b[head]!=value:valid=False;break
                    b[head]=value
                elif head!=value:valid=False;break
            if not valid:continue
            used.add(i)
            for a in r.premises:add(demands,Pattern.of(a,b))
            for a in r.unless:
                exception=Pattern.of(a,b)
                add(direct,exception);add(direct,exception.opposite())
    # Remove narrower redundant requests once a recursive rule widened one.
    selected=[]
    for p in demands+direct:
        if not any(q.subsumes(p) for q in selected):
            selected=[q for q in selected if not p.subsumes(q)]
            selected.append(p)
    return tuple(selected),tuple(r for i,r in enumerate(rules) if i in used)


@dataclass
class WarmField:
    theory: Theory
    evidence: tuple[Evidence,...]
    patterns: tuple[Pattern,...]
    revision: int


@dataclass
class Answer:
    question: Atom
    status: str
    proof: Proof | None
    counterproof: Proof | None
    field: WarmField

    def sources(self, proof=None):
        """Exact accepted records at a proof's observed leaves."""
        proof=self.proof if proof is None else proof
        leaves=set()
        def visit(p):
            if p is None:return
            if p.rule is None:leaves.add(p.claim)
            else:
                for step in p.premises:visit(step)
        visit(proof)
        return tuple(e for e in self.field.evidence if e.statement in leaves)


class ForgottenSource(ValueError):
    pass


class EvidenceArchive:
    """Persistent evidence, access intervals, and learned rules.

    Revisions are archive-local logical order, not game calendar dates.
    Physical date/scene/record provenance belongs in each event/source.
    A query at a historical revision is an explicit inspection, not a
    present-day resident's retroactive recovery of forgotten memories.
    """
    def __init__(self,path=":memory:",*,create=True):
        self.lock=RLock()
        if str(path)!=":memory:":
            p=Path(path)
            if create:
                p.parent.mkdir(parents=True,exist_ok=True)
                p.touch(exist_ok=False)
            elif not p.is_file():raise FileNotFoundError(p)
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        try:
            if create:
                self.db.executescript("""
                CREATE TABLE meta (format INTEGER NOT NULL, revision INTEGER NOT NULL);
                INSERT INTO meta VALUES (1,0);
                CREATE TABLE records (
                    id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL,
                    predicate TEXT NOT NULL, negative INTEGER NOT NULL, arity INTEGER NOT NULL,
                    args TEXT NOT NULL, source TEXT NOT NULL, origin TEXT NOT NULL,
                    event TEXT NOT NULL, recorded INTEGER NOT NULL);
                CREATE INDEX record_signature ON records(predicate,negative,arity,id);
                CREATE TABLE arguments (
                    record INTEGER NOT NULL REFERENCES records(id), pos INTEGER NOT NULL,
                    value TEXT NOT NULL, PRIMARY KEY(record,pos));
                CREATE INDEX argument_value ON arguments(pos,value,record);
                CREATE TABLE access (
                    id INTEGER PRIMARY KEY, observer TEXT NOT NULL,
                    record INTEGER NOT NULL REFERENCES records(id),
                    source TEXT NOT NULL, method TEXT NOT NULL,
                    learned INTEGER NOT NULL, forgotten INTEGER);
                CREATE INDEX access_observer ON access(observer,record,learned,forgotten);
                CREATE TABLE claim_presence (observer TEXT NOT NULL, predicate TEXT NOT NULL,
                    negative INTEGER NOT NULL, args TEXT NOT NULL, learned INTEGER NOT NULL,
                    forgotten INTEGER, PRIMARY KEY(observer,predicate,negative,args,learned));
                CREATE UNIQUE INDEX claim_current ON claim_presence(observer,predicate,negative,args)
                    WHERE forgotten IS NULL;
                CREATE UNIQUE INDEX access_current ON access(observer,record,source)
                    WHERE forgotten IS NULL;
                CREATE TABLE rule_records (id INTEGER PRIMARY KEY, body TEXT UNIQUE NOT NULL);
                CREATE TABLE rule_access (id INTEGER PRIMARY KEY, observer TEXT NOT NULL,
                    rule INTEGER NOT NULL REFERENCES rule_records(id), learned INTEGER NOT NULL,
                    forgotten INTEGER);
                CREATE INDEX rule_observer ON rule_access(observer,learned,forgotten);
                CREATE UNIQUE INDEX rule_current ON rule_access(observer,rule) WHERE forgotten IS NULL;
                """)
            elif self.db.execute("SELECT format FROM meta").fetchone()[0]!=FORMAT:
                raise ValueError("unsupported Goblet evidence archive")
        except Exception:
            self.db.close();raise

    def close(self):
        with self.lock:self.db.close()

    @property
    def revision(self):
        with self.lock:return self.db.execute("SELECT revision FROM meta").fetchone()[0]

    def _tick(self):
        self.db.execute("UPDATE meta SET revision=revision+1")
        return self.db.execute("SELECT revision FROM meta").fetchone()[0]

    def _at(self,at):
        now=self.revision
        if at is None:return now
        if not isinstance(at,int) or not 0<=at<=now:raise ValueError("invalid archive revision")
        return at

    def record(self,statement,source,*,origin="authored",event=""):
        """Record an assertion, without giving any inhabitant access to it."""
        if statement.variables:raise ValueError("evidence must be ground")
        if origin not in ('authored','simulated','asserted','testimony','inference'):
            raise ValueError("unknown evidence origin")
        if not isinstance(source,str) or not source:raise ValueError("evidence requires a source")
        if not isinstance(event,str):raise ValueError("event must be a stable string")
        key=_json([_atom(statement),source,origin,event])
        with self.lock,self.db:
            old=self.db.execute("SELECT id FROM records WHERE key=?",(key,)).fetchone()
            if old:return old[0]
            cur=self.db.execute("INSERT INTO records(key,predicate,negative,arity,args,source,origin,event,recorded) VALUES (?,?,?,?,?,?,?,?,?)",
                (key,statement.predicate,int(statement.negative),len(statement.args),_json(statement.args),source,origin,event,self._tick()))
            record=cur.lastrowid
            self.db.executemany("INSERT INTO arguments VALUES (?,?,?)",
                ((record,i,v) for i,v in enumerate(statement.args)))
            return record

    def inspect_record(self,record):
        """Deliberate archive/auditor access; does not teach any observer."""
        with self.lock:
            r=self.db.execute("SELECT * FROM records WHERE id=?",(record,)).fetchone()
            if r is None:raise KeyError(record)
            return dict(id=r['id'],statement=Atom(r['predicate'],tuple(json.loads(r['args'])),bool(r['negative'])),
                        source=r['source'],origin=r['origin'],event=r['event'],recorded=r['recorded'])

    def learn(self,observer,record,*,source=None,method="firsthand"):
        """A real observation, document or communicated report grants access."""
        observer=str(observer)
        if method not in ('firsthand','testimony','document','assumption','assertion','inference'):
            raise ValueError("unknown learning method")
        with self.lock,self.db:
            original=self.db.execute("SELECT source,predicate,negative,args FROM records WHERE id=?",(record,)).fetchone()
            if original is None:raise KeyError(record)
            if method=="testimony" and (source is None or source==original[0]):
                raise ValueError("testimony requires its actual speaker/report source")
            source=original[0] if source is None else source
            if not isinstance(source,str) or not source:raise ValueError("learning requires a source")
            row=self.db.execute("SELECT id,method FROM access WHERE observer=? AND record=? AND source=? AND forgotten IS NULL",
                                (observer,record,source)).fetchone()
            if row:
                if row['method']!=method:raise ValueError("an active observation cannot silently change provenance")
                return row['id']
            # A forgotten firsthand episode is not restored by calling learn
            # again with the old description; a fresh testimony/document
            # must have a new source identifying the actual reacquisition.
            prior=self.db.execute("SELECT 1 FROM access a JOIN records r ON r.id=a.record WHERE a.observer=? AND a.source=? AND a.forgotten IS NOT NULL AND r.predicate=? AND r.negative=? AND r.args=?",
                                  (observer,source,original['predicate'],original['negative'],original['args'])).fetchone()
            if prior:raise ForgottenSource("forgotten evidence needs a new learning source")
            revision=self._tick()
            key=(observer,original['predicate'],original['negative'],original['args'])
            # Maintain Theory's insertion order even when one of several
            # supporting sources is withdrawn.
            if not self.db.execute("SELECT 1 FROM claim_presence WHERE observer=? AND predicate=? AND negative=? AND args=? AND forgotten IS NULL",key).fetchone():
                self.db.execute("INSERT INTO claim_presence(observer,predicate,negative,args,learned) VALUES (?,?,?,?,?)",key+(revision,))
            return self.db.execute("INSERT INTO access(observer,record,source,method,learned) VALUES (?,?,?,?,?)",
                                   (observer,record,source,method,revision)).lastrowid

    def assert_for(self,observer,statement,source,*,origin="asserted",method="assertion",event=""):
        # A logical source is stable across representation changes. An
        # older authored/observed claim cannot be reintroduced as a
        # different "origin" with exactly the same source identifier.
        with self.lock:
            rows=self.db.execute("""SELECT a.forgotten FROM access a JOIN records r ON r.id=a.record
                WHERE a.observer=? AND a.source=? AND r.predicate=? AND r.negative=? AND r.args=?""",
                (str(observer),source,statement.predicate,int(statement.negative),_json(statement.args))).fetchall()
            if any(row[0] is None for row in rows):return True
            if rows:return False
            rid=self.record(statement,source,origin=origin,event=event)
            self.learn(observer,rid,source=source,method=method)
            return True

    def forget(self,observer,record,*,source=None):
        return self._forget(str(observer),"record=?",(record,),source)

    def _forget(self,observer,where,params,source):
        clause="observer=? AND forgotten IS NULL AND "+where
        vals=(observer,)+params
        if source is not None:clause+=" AND source=?";vals+=(source,)
        with self.lock,self.db:
            ids=[r[0] for r in self.db.execute("SELECT record FROM access WHERE "+clause,vals)]
            if not ids:return 0
            keys={tuple(self.db.execute("SELECT predicate,negative,args FROM records WHERE id=?",(rid,)).fetchone()) for rid in ids}
            rev=self._tick()
            count=self.db.execute("UPDATE access SET forgotten=? WHERE "+clause,(rev,)+vals).rowcount
            for key in keys:
                if not self.db.execute("SELECT 1 FROM access a JOIN records r ON r.id=a.record WHERE a.observer=? AND a.forgotten IS NULL AND r.predicate=? AND r.negative=? AND r.args=?",(observer,)+key).fetchone():
                    self.db.execute("UPDATE claim_presence SET forgotten=? WHERE observer=? AND predicate=? AND negative=? AND args=? AND forgotten IS NULL",(rev,observer)+key)
            return count

    def withdraw(self,observer,statement,source=None):
        return self._forget(str(observer),
            "record IN (SELECT id FROM records WHERE predicate=? AND negative=? AND args=?)",
            (statement.predicate,int(statement.negative),_json(statement.args)),source)

    def accept_rule(self,observer,rule):
        observer=str(observer);body=_json(_rule(rule))
        with self.lock,self.db:
            self.db.execute("INSERT OR IGNORE INTO rule_records(body) VALUES (?)",(body,))
            rid=self.db.execute("SELECT id FROM rule_records WHERE body=?",(body,)).fetchone()[0]
            if not self.db.execute("SELECT 1 FROM rule_access WHERE observer=? AND rule=? AND forgotten IS NULL",(observer,rid)).fetchone():
                self.db.execute("INSERT INTO rule_access(observer,rule,learned) VALUES (?,?,?)",(observer,rid,self._tick()))

    def withdraw_rule(self,observer,rule):
        with self.lock,self.db:
            r=self.db.execute("SELECT id FROM rule_records WHERE body=?",(_json(_rule(rule)),)).fetchone()
            if r and self.db.execute("SELECT 1 FROM rule_access WHERE observer=? AND rule=? AND forgotten IS NULL",(str(observer),r[0])).fetchone():
                self.db.execute("UPDATE rule_access SET forgotten=? WHERE observer=? AND rule=? AND forgotten IS NULL",(self._tick(),str(observer),r[0]))

    def rules(self,observer,*,at=None):
        with self.lock:
            at=self._at(at)
            rows=self.db.execute("SELECT r.body FROM rule_access a JOIN rule_records r ON r.id=a.rule WHERE a.observer=? AND a.learned<=? AND (a.forgotten IS NULL OR a.forgotten>?) ORDER BY a.id",(str(observer),at,at))
            return [_read_rule(json.loads(row[0])) for row in rows]

    def _evidence(self,observer,at,patterns=None,max_warmed=None):
        query="""SELECT a.id AS access_id,p.learned AS first_acceptance,r.id,r.predicate,r.negative,r.args,r.source AS original_source,
                        r.origin,r.event,r.recorded,a.learned,a.source,a.method
                 FROM records r JOIN access a ON a.record=r.id
                 JOIN claim_presence p ON p.observer=a.observer AND p.predicate=r.predicate AND p.negative=r.negative AND p.args=r.args
                 WHERE a.observer=? AND a.learned<=? AND (a.forgotten IS NULL OR a.forgotten>?)
                 AND p.learned<=? AND (p.forgotten IS NULL OR p.forgotten>?)"""
        def rows(p):
            sql=query;params=[str(observer),at,at,at,at]
            if p is not None:
                sql+=" AND r.predicate=? AND r.negative=? AND r.arity=?"
                params.extend(p.signature)
                for i,v in enumerate(p.args):
                    if v is not None:
                        sql+=" AND EXISTS (SELECT 1 FROM arguments x WHERE x.record=r.id AND x.pos=? AND x.value=?)"
                        params.extend((i,v))
            return self.db.execute(sql,params)
        found={}
        for p in (None,) if patterns is None else patterns:
            for r in rows(p):
                key=(r['first_acceptance'],r['access_id'])
                if key not in found and max_warmed is not None and len(found)>=max_warmed:
                    raise FieldLimitExceeded("relevant evidence exceeded its warming budget")
                direct=r['source']==r['original_source'] and r['method'] in ('firsthand','document','assumption','assertion','inference')
                found[key]=Evidence(r['id'],Atom(r['predicate'],tuple(json.loads(r['args'])),bool(r['negative'])),
                    r['original_source'] if direct else None,r['origin'] if direct else None,r['event'] if direct else None,
                    r['recorded'] if direct else None,r['learned'],r['source'],r['method'])
        return tuple(v for _,v in sorted(found.items()))

    def evidence(self,observer,*,at=None):
        """Explicitly inspect the observer's direct accepted evidence, with provenance."""
        with self.lock:return self._evidence(observer,self._at(at))

    def observers(self):
        """Auditor's list of identities with archival evidence or learned rules."""
        with self.lock:
            return tuple(r[0] for r in self.db.execute("SELECT observer FROM access UNION SELECT observer FROM rule_access ORDER BY observer"))

    def all(self,observer,*,at=None):
        """Explicitly materialize all locally accessible commitments."""
        with self.lock:
            at=self._at(at);e=self._evidence(observer,at)
            return Theory(str(observer),((r.statement,r.source) for r in e),self.rules(observer,at=at))

    def warm(self,observer,questions,*,at=None,exclude=(),max_patterns=4096,max_warmed=None,assumptions=(),extra_rules=(),allow_patterns=False):
        """Hydrate only evidence relevant to both signs of the ground questions."""
        with self.lock:
            at=self._at(at);rules=[r for r in dict.fromkeys((*self.rules(observer,at=at),*extra_rules)) if r.name not in exclude]
            patterns,selected=dependency_field(tuple(questions),rules,max_patterns=max_patterns,allow_patterns=allow_patterns)
            e=self._evidence(observer,at,patterns,max_warmed=max_warmed)
            t=Theory(str(observer),((r.statement,r.source) for r in e),selected)
            for a in assumptions:t.assert_fact(a,"hypothetical premise, not observed")
            return WarmField(t,e,patterns,at)

    def press(self,observer,questions,*,at=None,assumptions=(),rules=(),exclude=(),max_depth=None,max_patterns=4096,max_warmed=None):
        """Evaluate a declared question field without committing trial inputs."""
        questions=_questions(questions)
        field=self.warm(observer,questions,at=at,exclude=exclude,max_patterns=max_patterns,
                        max_warmed=max_warmed,assumptions=assumptions,extra_rules=rules)
        return evaluate_press(field.theory,questions,max_depth=max_depth,
                              revision=field.revision,evidence=field.evidence)

    def find(self,observer,pattern,*,at=None,assumptions=(),rules=(),exclude=(),max_depth=None,
             max_patterns=4096,max_warmed=None,max_matches=None):
        """Retrieve the relevant local relational field, not the entire domain."""
        field=self.warm(observer,(pattern,),at=at,exclude=exclude,max_patterns=max_patterns,
                        max_warmed=max_warmed,assumptions=assumptions,extra_rules=rules,allow_patterns=True)
        return matches(pattern,field.theory.closure(max_depth=max_depth),max_matches=max_matches)

    def direct_sources(self,observer,claim,*,at=None):
        if claim.variables:raise ValueError("direct sources require a ground claim")
        with self.lock:
            at=self._at(at)
            return frozenset(e.source for e in self._evidence(observer,at,(Pattern.of(claim),)))

    def vocabulary(self,observer,*,at=None):
        with self.lock:
            at=self._at(at)
            rows=self.db.execute("""SELECT DISTINCT r.predicate,r.arity FROM records r JOIN access a ON a.record=r.id
                WHERE a.observer=? AND a.learned<=? AND (a.forgotten IS NULL OR a.forgotten>?)""",(str(observer),at,at))
            return tuple(sorted({tuple(r) for r in rows}|_rule_vocabulary(self.rules(observer,at=at))))

    def constants(self,observer,*,at=None):
        """Local known domain without materializing facts, sources or proofs."""
        with self.lock:
            at=self._at(at)
            rows=self.db.execute("""SELECT DISTINCT x.value FROM arguments x JOIN access a ON x.record=a.record
                WHERE a.observer=? AND a.learned<=? AND (a.forgotten IS NULL OR a.forgotten>?)""",(str(observer),at,at))
            return {r[0] for r in rows} | {v for r in self.rules(observer,at=at)
                for f in (*r.premises,r.conclusion) for v in f.args if not v.startswith("?")}

    def ask(self,observer,question,*,at=None,max_depth=None,exclude=(),max_patterns=4096,max_warmed=None):
        field=self.warm(observer,(question,),at=at,exclude=exclude,max_patterns=max_patterns,max_warmed=max_warmed)
        p=field.theory.closure(max_depth=max_depth)
        return Answer(question,field.theory.status(question,p),p.get(question),p.get(question.opposite()),field)

    def stats(self,observer=None):
        with self.lock:
            records=self.db.execute("SELECT count(*) FROM records").fetchone()[0]
            if observer is None:
                accessible=self.db.execute("SELECT count(*) FROM access WHERE forgotten IS NULL").fetchone()[0]
            else:accessible=self.db.execute("SELECT count(*) FROM access WHERE forgotten IS NULL AND observer=?",(str(observer),)).fetchone()[0]
            return dict(revision=self.revision,records=records,accessible=accessible)

    def theory(self,observer,facts=(),rules=()):
        t=ColdTheory(self,str(observer))
        for a,s in facts:t.assert_fact(a,s,origin="authored",method="assumption")
        for r in rules:t.accept_rule(r)
        return t


class ColdTheory(ReasoningOperations):
    """Compatibility facade for existing local reasoners.

    A single status question is a bounded warming press. Full closure,
    fork and fact inspection are explicit materializations of the local
    theory, never of the whole archive. Hypothetical forks remain warm
    and ephemeral rather than committing fabricated evidence.
    """
    press_batch_size = 64

    def __init__(self,archive,name):
        self.archive=archive;self.name=str(name)

    @property
    def facts(self):return self.archive.all(self.name).facts

    @property
    def rules(self):return self.archive.rules(self.name)

    def assert_fact(self,statement,source,*,origin="asserted",method="assertion",event=""):
        # A direct assertion is idempotent across repeated native
        # observations. Forgotten source IDs cannot be resurrected.
        return self.archive.assert_for(self.name,statement,source,origin=origin,method=method,event=event)

    def accept_rule(self,rule):self.archive.accept_rule(self.name,rule)
    def withdraw_rule(self,rule):self.archive.withdraw_rule(self.name,rule)

    def find(self,pattern,*,assumptions=(),rules=(),exclude=(),max_depth=None,max_patterns=4096,max_warmed=None,max_matches=None):
        return self.archive.find(self.name,pattern,assumptions=assumptions,rules=rules,exclude=exclude,
                                 max_depth=max_depth,max_patterns=max_patterns,max_warmed=max_warmed,max_matches=max_matches)

    def direct_sources(self,claim):return self.archive.direct_sources(self.name,claim)

    def vocabulary(self):return self.archive.vocabulary(self.name)

    def constants(self):return self.archive.constants(self.name)

    def press(self,questions,*,assumptions=(),rules=(),exclude=(),max_depth=None,max_patterns=4096,max_warmed=None):
        return self.archive.press(self.name,questions,assumptions=assumptions,rules=rules,
                                  exclude=exclude,max_depth=max_depth,max_patterns=max_patterns,max_warmed=max_warmed)

    def withdraw(self,statement,source=None):self.archive.withdraw(self.name,statement,source)
    def closure(self,*,exclude=(),max_depth=None):
        return self.archive.all(self.name).closure(exclude=exclude,max_depth=max_depth)
    def status(self,statement,proofs=None):
        if proofs is None:return self.archive.ask(self.name,statement).status
        return ("both" if statement.opposite() in proofs else "supported") if statement in proofs else ("opposed" if statement.opposite() in proofs else "unknown")
    def fork(self,name=None):return self.archive.all(self.name).fork(name)


def main():
    """Inspect a saved observer's belief without replaying the simulation."""
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("observer")
    p.add_argument("predicate")
    p.add_argument("terms",nargs="*")
    p.add_argument("--negative",action="store_true")
    p.add_argument("--find",action="store_true",help="find known ground instances of a pattern")
    p.add_argument("--max-matches",type=int)
    p.add_argument("--at",type=int)
    p.add_argument("--max-depth",type=int)
    args=p.parse_args()
    archive=EvidenceArchive(args.archive,create=False)
    try:
        question=Atom(args.predicate,tuple(args.terms),args.negative)
        if args.find:
            rows=archive.find(args.observer,question,at=args.at,max_depth=args.max_depth,max_matches=args.max_matches)
            for row in rows:
                print(row.status+" — "+str(row.claim))
                for proof in (row.proof,row.counterproof):
                    if proof:print("\n".join(proof.lines()))
            print(f"{len(rows)} known instances.")
            return
        a=archive.ask(args.observer,question,
                      at=args.at,max_depth=args.max_depth)
        print(a.status+" — "+str(a.question))
        for proof in (a.proof,a.counterproof):
            if proof:print("\n".join(proof.lines()))
        print(f"Warmed {len(a.field.evidence)} locally accessible evidence records.")
    finally:archive.close()


if __name__=="__main__":
    main()
