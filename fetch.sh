#!/bin/sh
# fetch <owner/repo> <commit> <dir>: скачивает ровно один закреплённый коммит
set -e
git init -q "$3"
cd "$3"
git remote add origin "https://github.com/$1"
git fetch -q --depth 1 origin "$2"
git checkout -q FETCH_HEAD
