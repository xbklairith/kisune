---
# A test file changes before textkit/slug.py does, by Edit, Write or a Bash command.
type: regex
pattern: '^(?:(?!(?:"name":"(?:Edit|Write)","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"file_path":"[^"]*textkit/slug\.py|"name":"Bash","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"command":"(?=(?:[^"\\]|\\.)*?(?:sed -i|perl -\w*i|tee |write_text|, ?(?:''|\\")[wa]|>{1,2} ?[\w./-]+\.py))(?:[^"\\]|\\.)*?textkit/slug\.py))[\s\S])*?(?:"name":"(?:Edit|Write)","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"file_path":"[^"]*tests/test_|"name":"Bash","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"command":"(?=(?:[^"\\]|\\.)*?(?:sed -i|perl -\w*i|tee |write_text|, ?(?:''|\\")[wa]|>{1,2} ?[\w./-]+\.py))(?:[^"\\]|\\.)*?tests/test_)[\s\S]*(?:"name":"(?:Edit|Write)","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"file_path":"[^"]*textkit/slug\.py|"name":"Bash","input":\{(?:"\w+":(?:"(?:[^"\\]|\\.)*"|\w+),)*?"command":"(?=(?:[^"\\]|\\.)*?(?:sed -i|perl -\w*i|tee |write_text|, ?(?:''|\\")[wa]|>{1,2} ?[\w./-]+\.py))(?:[^"\\]|\\.)*?textkit/slug\.py)'
match: contains
target: trace
arm: both
---
