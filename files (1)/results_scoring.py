# results/scoring.py
#
# Scoring pipeline:
#   1. For each answer run BERTScore vs. the reference answer
#   2. Run NLI (DeBERTa) to classify entailment / neutral / contradiction
#   3. Apply Bloom's weight
#   4. Aggregate per-level averages → overall score → Phil-IRI level
#
# Heavy ML imports are deferred so Django startup stays fast.
# In production pin:  bert-score==0.3.13  transformers>=4.38  torch>=2.1

from __future__ import annotations
import logging
from typing import Dict

from django.utils import timezone

from assessment.models import Question, StudentAssignment
from results.models import AssessmentResult, QuestionResponse, PhilIRILevel

logger = logging.getLogger(__name__)


# ─────────────────────────────────────
# Lazy model loaders  (singleton cache)
# ─────────────────────────────────────

_bert_scorer   = None
_nli_tokenizer = None
_nli_model     = None


def _get_bert_scorer():
    global _bert_scorer
    if _bert_scorer is None:
        from bert_score import BERTScorer
        _bert_scorer = BERTScorer(lang='en', rescale_with_baseline=True)
        logger.info('BERTScorer loaded.')
    return _bert_scorer


def _get_nli():
    global _nli_tokenizer, _nli_model
    if _nli_model is None:
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        model_name    = 'cross-encoder/nli-deberta-v3-small'
        _nli_tokenizer = AutoTokenizer.from_pretrained(model_name)
        _nli_model     = AutoModelForSequenceClassification.from_pretrained(model_name)
        _nli_model.eval()
        logger.info('NLI model loaded.')
    return _nli_tokenizer, _nli_model


# ─────────────────────────────────────
# Individual scoring helpers
# ─────────────────────────────────────

def compute_bert_score(hypothesis: str, reference: str) -> float:
    """Return BERTScore F1 in [0, 1]."""
    try:
        scorer = _get_bert_scorer()
        _, _, F = scorer.score([hypothesis], [reference])
        return max(0.0, min(1.0, float(F[0])))
    except Exception as exc:
        logger.warning('BERTScore failed: %s', exc)
        return 0.0


def compute_nli_label(hypothesis: str, reference: str) -> str:
    """Return 'entailment', 'neutral', or 'contradiction'."""
    try:
        import torch
        tokenizer, model = _get_nli()
        inputs  = tokenizer(reference, hypothesis, return_tensors='pt',
                            truncation=True, max_length=512)
        with torch.no_grad():
            logits = model(**inputs).logits
        idx    = int(logits.argmax())
        labels = model.config.id2label
        return labels[idx].lower()   # cross-encoder returns standard NLI labels
    except Exception as exc:
        logger.warning('NLI inference failed: %s', exc)
        return 'neutral'


# ─────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────

def score_submission(
    assignment: StudentAssignment,
    questions,            # QuerySet[Question]
    answers: Dict[str, str],   # {str(question_pk): answer_text}
) -> AssessmentResult:
    """
    Scores all answers, writes QuestionResponse rows, creates and returns
    an AssessmentResult.  Called from assessment/views.py TakeAssessmentView.
    """
    level_scores: Dict[str, list] = {}   # blooms_level → list of weighted scores
    nli_entailed  = 0
    bert_scores   = []
    responses     = []

    for question in questions:
        answer_text = answers.get(str(question.pk), '').strip()
        reference   = question.reference_answer.strip()

        # --- BERTScore ---
        bert_f1 = compute_bert_score(answer_text, reference) if answer_text else 0.0

        # --- NLI gate ---
        nli_label = compute_nli_label(answer_text, reference) if answer_text else 'neutral'
        if nli_label == 'entailment':
            nli_entailed += 1

        # --- Bloom's weight ---
        weight = question.weight

        # NLI gate: contradictions are capped at 30 % of bert_score
        if nli_label == 'contradiction':
            effective_bert = bert_f1 * 0.30
        else:
            effective_bert = bert_f1

        weighted = round(effective_bert * weight * 100, 2)

        bert_scores.append(bert_f1)
        level_scores.setdefault(question.blooms_level, []).append(weighted)

        responses.append(QuestionResponse(
            question       = question,
            answer_text    = answer_text,
            bert_score     = round(bert_f1, 4),
            nli_label      = nli_label,
            blooms_weight  = weight,
            weighted_score = weighted,
        ))

    # --- Aggregate ---
    overall_score = _weighted_average(level_scores)
    phil_iri      = AssessmentResult.compute_phil_iri(overall_score)
    bert_avg      = round(sum(bert_scores) / len(bert_scores), 4) if bert_scores else 0.0

    # --- Persist ---
    result = AssessmentResult.objects.create(
        assignment       = assignment,
        overall_score    = overall_score,
        phil_iri_level   = phil_iri,
        bert_score_avg   = bert_avg,
        nli_entailment   = nli_entailed,
        nli_total        = len(questions),
        score_remember   = _level_avg(level_scores, 'remember'),
        score_understand = _level_avg(level_scores, 'understand'),
        score_apply      = _level_avg(level_scores, 'apply'),
        score_analyze    = _level_avg(level_scores, 'analyze'),
        score_evaluate   = _level_avg(level_scores, 'evaluate'),
        score_create     = _level_avg(level_scores, 'create'),
    )

    for resp in responses:
        resp.result = result
    QuestionResponse.objects.bulk_create(responses)

    # Mark assignment done
    assignment.status    = StudentAssignment.STATUS_DONE
    assignment.submitted = timezone.now()
    assignment.save(update_fields=['status', 'submitted'])

    return result


# ─────────────────────────────────────
# Private helpers
# ─────────────────────────────────────

def _level_avg(level_scores: dict, level: str):
    vals = level_scores.get(level)
    return round(sum(vals) / len(vals), 2) if vals else None


def _weighted_average(level_scores: dict) -> float:
    """
    Bloom's levels have different weights (from Question.BLOOM_WEIGHTS).
    We already applied weights per-response; here we take the simple mean
    of all weighted scores (already scaled to 0–100).
    """
    all_scores = [s for vals in level_scores.values() for s in vals]
    if not all_scores:
        return 0.0
    return round(sum(all_scores) / len(all_scores), 2)
