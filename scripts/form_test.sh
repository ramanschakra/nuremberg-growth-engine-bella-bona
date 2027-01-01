#!/bin/zsh
# Send the n8n form from the command line: form_test.sh "City" number "Company"; prints the page to open for the result
curl -s -m 100 -X POST localhost:5678/form/lead-engine --form-string "field-0=$1" --form-string "field-1=$2" --form-string "field-2=$3" | grep -oE 'http[^"]*'
