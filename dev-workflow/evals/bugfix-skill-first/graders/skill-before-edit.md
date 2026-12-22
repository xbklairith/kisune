---
# A Skill call precedes the first file change, made with Edit, Write or a Bash command.
type: regex
pattern: '^(?:(?!(?:"name":"(?:Edit|Write)","input"|"name":"Bash","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"command":"(?:[^"\\]|\\.)*?(?:sed -i|perl -\w*i|tee |write_text|, ?(?:''|\\")[wa]|>{1,2} ?[\w./-]+\.py)))[\s\S])*?"name":"Skill"[\s\S]*(?:"name":"(?:Edit|Write)","input"|"name":"Bash","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"command":"(?:[^"\\]|\\.)*?(?:sed -i|perl -\w*i|tee |write_text|, ?(?:''|\\")[wa]|>{1,2} ?[\w./-]+\.py))'
match: contains
target: trace
arm: both
---
