"""Select the Auto headline using the same policy in the app and audit."""


def auto_decision(result):
    model = result['classroom'] or result['contest']
    bound = result['symbolic']
    evidence = result['contest_evidence']
    ensemble_review = not result['classroom'] and result['ensemble'].get('review')
    confident = model['score'] >= .55 and model['gap'] >= .15 and not ensemble_review
    if result['review']:
        return {'kind': 'review', 'label': 'Review suggested', 'confident': False}
    if bound and bound['assumptions']:
        return {'kind': 'conditional', 'label': bound['bound'], 'confident': False}
    if evidence:
        return {'kind': 'static', 'label': evidence['label'], 'confident': False}
    if not confident and not bound:
        return {'kind': 'review', 'label': 'Review suggested', 'confident': False}
    return {'kind': 'model', 'label': model['label'], 'confident': confident}
