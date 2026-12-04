IMAGE = voiceaudit:1.0.0
.PHONY: run local test

run:            ## one command: build image (runs tests), audit 100k calls
	docker build -t $(IMAGE) .
	mkdir -p out
	docker run --rm --network none --user $$(id -u):$$(id -g) -v "$(CURDIR)/out:/app/out" $(IMAGE)

local:          ## same without Docker (Python 3.11+)
	PYTHONPATH=src python3 -m voiceaudit demo
	PYTHONPATH=src python3 -m voiceaudit verify

test:
	PYTHONPATH=src python3 -m unittest discover -s tests -v
