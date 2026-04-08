from orchestrator.Intent import predict_intent

school_intent = predict_intent("介绍下安亭小学,我家小孩能上吗？")
print(f"intent: {school_intent}")