name: alveo-status
steps:
  - id: summary
    run: |
      python3 -I -c '
      import json, os
      raw = os.environ.get("ALVEO_STATUS_JSON", "")
      if len(os.fsencode(raw)) > 512:
          raise SystemExit(1)
      def unique(pairs):
          fields = dict(pairs)
          if len(fields) != len(pairs):
              raise ValueError
          return fields
      try:
          state = json.loads(raw, object_pairs_hook=unique)
      except ValueError:
          raise SystemExit(1) from None
      if type(state) is not dict or set(state) != {"completed", "open"}:
          raise SystemExit(1)
      if any(type(n) is not int or n < 0 for n in state.values()):
          raise SystemExit(1)
      print(state["completed"], "of", sum(state.values()), "completed")
      '
