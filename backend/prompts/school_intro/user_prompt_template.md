【对话历史】
{% if conversation_history %}
{% for ep in conversation_history %}
{{ep.role}}: {{ep.content}}
{% endfor %}
{% else %}
无历史对话
{% endif %}

【用户问题】
{{user_query}}

【学校名称】
{{school_name}}

【当前已识别的家庭情况】
{{profile}}

【已知事实】

{{facts}}

【小区查询】
{% if from_community_query %}
您询问的是小区「{{community_name}}」的对口学校信息。

根据系统数据，该小区对口的小学为：
{% for school in matched_schools %}
- {{school.school_name}}{% if school.community_info.admission_stability %}（入学稳定性：{{school.community_info.admission_stability}}）{% endfor %}
{% endfor %}

{% if asked_school %}
用户还询问了该小区是否对口「{{asked_school}}」小学。请在回答中明确说明：
- 如果「{{asked_school}}」是该小区的对口学校，请确认
- 如果「{{asked_school}}」不是该小区的对口学校，请说明该小区的实际对口学校
{% endif %}

请基于以上信息回答用户问题。
{% endif %}
