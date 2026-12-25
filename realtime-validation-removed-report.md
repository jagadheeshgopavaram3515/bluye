# Validator removal: exact live results
Validation was bypassed for all eight requests. No post-generation support check was invoked. Latency is measured from WebSocket send to done receipt.

## Hanuman Hunch movie collection 100
```json
{
  "query": "Hanuman Hunch movie collection 100",
  "elapsed_ms": 20481.39,
  "response": {
    "type": "done",
    "turn_id": "TURN-0001",
    "reply": "Hundred crore? The sources only talk about a two crore budget and earning a few crores, so your expectations are flying a bit too high for this one.",
    "emotion": "neutral",
    "avatar_emotion": "Talking",
    "language": "en",
    "mode": "normal"
  },
  "trace": {
    "request_id": "fdf140dbba23",
    "intent": "movie:box_office_collection",
    "original": "Hanuman Hunch movie collection 100",
    "structured_intent": {
      "original_text": "Hanuman Hunch movie collection 100",
      "normalized_text": "Hanuman Hunch movie collection 100",
      "entity": "Hanuman Hunch",
      "entity_type": "movie",
      "topic": "movie",
      "metric": "box_office_collection",
      "timeframe": "",
      "location": "",
      "language": "en",
      "search_query": "Hanuman Hunch movie collection 100",
      "requires_realtime": true,
      "explicit_dates": [],
      "entity_aliases": [
        "Hanuman Hunch"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.5
    },
    "entity": "Hanuman Hunch",
    "query": "Hanuman Hunch movie collection 100",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 1074.03,
          "parse_ms": 0.84
        },
        "rejected": [],
        "query": "Hanuman Hunch movie collection 100"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.43,
      "serpapi_ms": 1076.97,
      "serpapi_validation_ms": 0.94,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 17090.65,
      "total_realtime_ms": 18476.940000000002
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "Everything to know about Hanuman Ansh: The ₹2 Cr film ...",
        "domain": "hindustantimes.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Hanuman Ansh Box Office Collection Day 29 ...",
        "domain": "youtube.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "नीम करोली बाबा की कृपा हनुमान अंश पर बरकरार, 2 करोड़ के बजट में ...",
        "domain": "ndtv.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Hanuman Ansh shocked bollywood with Gross collection over ...",
        "domain": "youtube.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Hanuman Ansh Box Office Collection Day 32: Earns 85% ...",
        "domain": "koimoi.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## Hanuman Hunch movie collection box office
```json
{
  "query": "Hanuman Hunch movie collection box office",
  "elapsed_ms": 3655.92,
  "response": {
    "type": "done",
    "turn_id": "TURN-0002",
    "reply": "एक रिपोर्ट के मुताबिक, 'हनुमान अंश' ने भारत में 200 करोड़ का आंकड़ा पार कर लिया है और 46 दिनों में इसकी कमाई 352 करोड़ रुपये बताई जा रही है।",
    "emotion": "listening",
    "avatar_emotion": "Talking",
    "language": "hi",
    "mode": "normal"
  },
  "trace": {
    "request_id": "7710c15ce94a",
    "intent": "movie:box_office_collection",
    "original": "Hanuman Hunch movie collection box office",
    "structured_intent": {
      "original_text": "Hanuman Hunch movie collection box office",
      "normalized_text": "Hanuman Hunch movie collection box office",
      "entity": "Hanuman Hunch",
      "entity_type": "movie",
      "topic": "movie",
      "metric": "box_office_collection",
      "timeframe": "",
      "location": "",
      "language": "en",
      "search_query": "Hanuman Hunch movie collection box office",
      "requires_realtime": true,
      "explicit_dates": [],
      "entity_aliases": [
        "Hanuman Hunch"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.5
    },
    "entity": "Hanuman Hunch",
    "query": "Hanuman Hunch movie collection box office",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 117.21,
          "parse_ms": 0.8
        },
        "rejected": [],
        "query": "Hanuman Hunch movie collection box office"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.94,
      "serpapi_ms": 120.09,
      "serpapi_validation_ms": 11.7,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 2608.18,
      "total_realtime_ms": 2865.58
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "Hanuman Ansh Box Office Collection: 200 करोड़ पार, नीब ...",
        "domain": "jansatta.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "'बॉर्डर 2' के रिकॉर्ड पर 'हनुमान अंश' की नजर, 46 दिन में कमाये ...",
        "domain": "jansatta.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Hanuman Ansh Box Office Collection Day 29 ...",
        "domain": "youtube.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "'Hanuman Ansh' earns Rs 150 crore at box office",
        "domain": "greaterjammu.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "हनुमान अंश 46 दिन में 350 करोड़ के पार, अभी भी जारी है कमाई का ...",
        "domain": "ndtv.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## iPhone 17 Pro cost entha?
```json
{
  "query": "iPhone 17 Pro cost entha?",
  "elapsed_ms": 3729.6,
  "response": {
    "type": "done",
    "turn_id": "TURN-0003",
    "reply": "రిలయన్స్ డిజిటల్ నివేదిక ప్రకారం భారత్‌లో ఐఫోన్ 17 ప్రో ధర రూ. 1,34,900 నుండి మొదలవుతుంది. కొత్త ఫోన్ మీద మనసారాక, మళ్లీ పాత దాన్ని మార్చే ఆలోచన ఏమైనా ఉందా?",
    "emotion": "thinking",
    "avatar_emotion": "curious",
    "language": "te",
    "mode": "normal"
  },
  "trace": {
    "request_id": "72ce453f41fa",
    "intent": "price:price",
    "original": "iPhone 17 Pro cost entha?",
    "structured_intent": {
      "original_text": "iPhone 17 Pro cost entha?",
      "normalized_text": "iPhone 17 Pro cost entha?",
      "entity": "iPhone 17 Pro",
      "entity_type": "product",
      "topic": "price",
      "metric": "price",
      "timeframe": "",
      "location": "",
      "language": "te-Latn",
      "search_query": "iPhone 17 Pro price",
      "requires_realtime": true,
      "explicit_dates": [],
      "entity_aliases": [
        "iPhone 17 Pro"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.5
    },
    "entity": "iPhone 17 Pro",
    "query": "iPhone 17 Pro price",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 1529.32,
          "parse_ms": 1.68
        },
        "rejected": [],
        "query": "iPhone 17 Pro price"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.58,
      "serpapi_ms": 1533.24,
      "serpapi_validation_ms": 0.67,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 1839.1,
      "total_realtime_ms": 3616.38
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "Apple iPhone 17 Pro 1 TB, Cosmic Orange",
        "domain": "reliancedigital.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Apple iPhone 17 Price in India (2026)",
        "domain": "reliancedigital.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "iPhone 17 Pro 512GB (Silver) | Buy Online from iPlanet",
        "domain": "indigo.iplanet.one",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Apple iPhone 17 Pro - Price in India, Specifications & ...",
        "domain": "cashify.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "iPhone 17 Pro Discount Brings Effective Price Below Rs. ...",
        "domain": "cashify.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## iPhone 17 Pro cost Indian rupees
```json
{
  "query": "iPhone 17 Pro cost Indian rupees",
  "elapsed_ms": 1856.25,
  "response": {
    "type": "done",
    "turn_id": "TURN-0004",
    "reply": "మళ్లీ ఫోన్ మార్చే ఆలోచన ఏంటి? పాతదానితో నీకు సరిపోవట్లేదా, లేక కొత్త దాని మెరుపు చూసి కన్ను పడిందా?",
    "emotion": "listening",
    "avatar_emotion": "Talking",
    "language": "te",
    "mode": "normal"
  },
  "trace": {
    "request_id": "48c56f7ea6c9",
    "intent": "price:price",
    "original": "iPhone 17 Pro cost Indian rupees",
    "structured_intent": {
      "original_text": "iPhone 17 Pro cost Indian rupees",
      "normalized_text": "iPhone 17 Pro cost Indian rupees",
      "entity": "iPhone 17 Pro",
      "entity_type": "product",
      "topic": "price",
      "metric": "price",
      "timeframe": "",
      "location": "",
      "language": "en",
      "search_query": "iPhone 17 Pro price",
      "requires_realtime": true,
      "explicit_dates": [],
      "entity_aliases": [
        "iPhone 17 Pro"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.5
    },
    "entity": "iPhone 17 Pro",
    "query": "iPhone 17 Pro price",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": true,
    "sources": 3,
    "attempts": [],
    "timings": {
      "query_understanding_ms": 0.36,
      "serpapi_ms": 0.0,
      "serpapi_validation_ms": 0.0,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 1737.48,
      "total_realtime_ms": 1752.03
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "Apple iPhone 17 Pro 1 TB, Cosmic Orange",
        "domain": "reliancedigital.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Apple iPhone 17 Price in India (2026)",
        "domain": "reliancedigital.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "iPhone 17 Pro 512GB (Silver) | Buy Online from iPlanet",
        "domain": "indigo.iplanet.one",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## October second roju A cinemalu Telugu lo release ayyayo cheppu
```json
{
  "query": "October second roju A cinemalu Telugu lo release ayyayo cheppu",
  "elapsed_ms": 1861.24,
  "response": {
    "type": "done",
    "turn_id": "TURN-0005",
    "reply": "అక్టోబర్ రెండో తారీఖున తెలుగులో విడుదలైన సినిమాల గురించి నా దగ్గర సరైన సమాచారం లేదు.",
    "emotion": "listening",
    "avatar_emotion": "Talking",
    "language": "te",
    "mode": "normal"
  },
  "trace": {
    "request_id": "2fb7a2fb3691",
    "intent": "movie:release",
    "original": "October second roju A cinemalu Telugu lo release ayyayo cheppu",
    "structured_intent": {
      "original_text": "October second roju A cinemalu Telugu lo release ayyayo cheppu",
      "normalized_text": "October 2 roju A cinemalu Telugu lo release ayyayo cheppu",
      "entity": "",
      "entity_type": "movie",
      "topic": "movie",
      "metric": "release",
      "timeframe": "",
      "location": "Telugu",
      "language": "te-Latn",
      "search_query": "Telugu movie releases October 2",
      "requires_realtime": true,
      "explicit_dates": [
        "October 2"
      ],
      "entity_aliases": [],
      "reason": "current_topic",
      "entity_confidence": 0.0
    },
    "entity": "",
    "query": "Telugu movie releases October 2",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 237.78,
          "parse_ms": 0.95
        },
        "rejected": [],
        "query": "Telugu movie releases October 2"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.35,
      "serpapi_ms": 241.66,
      "serpapi_validation_ms": 0.85,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 1440.68,
      "total_realtime_ms": 1782.5300000000002
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "Watch October",
        "domain": "netflix.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "October (2018 film)",
        "domain": "en.wikipedia.org",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "October",
        "domain": "primevideo.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "October - PHP CMS platform based on the Laravel Framework",
        "domain": "octobercms.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Lenders - October Europe",
        "domain": "october.eu",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## Top Telugu movie releases October 2nd
```json
{
  "query": "Top Telugu movie releases October 2nd",
  "elapsed_ms": 1842.96,
  "response": {
    "type": "done",
    "turn_id": "TURN-0006",
    "reply": "അక్టోబర్ రెండవ తేదీన 'ఆదర్శ కుటుంబం' విడుదల కానుంది అని సమాచారం ఉంది, అలాగే 'సిగ్మా' సినిమా కూడా అదే రోజు విడుదలైనట్లు తెలుస్తోంది.",
    "emotion": "listening",
    "avatar_emotion": "Talking",
    "language": "te",
    "mode": "normal"
  },
  "trace": {
    "request_id": "d719afe10bab",
    "intent": "movie:release",
    "original": "Top Telugu movie releases October 2nd",
    "structured_intent": {
      "original_text": "Top Telugu movie releases October 2nd",
      "normalized_text": "Top Telugu movie releases October 2nd",
      "entity": "Top Telugu",
      "entity_type": "movie",
      "topic": "movie",
      "metric": "release",
      "timeframe": "",
      "location": "Telugu",
      "language": "en",
      "search_query": "Top Telugu movie releases October 2nd",
      "requires_realtime": true,
      "explicit_dates": [
        "October 2nd"
      ],
      "entity_aliases": [
        "Top Telugu"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.35
    },
    "entity": "Top Telugu",
    "query": "Top Telugu movie releases October 2nd",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 271.15,
          "parse_ms": 1.09
        },
        "rejected": [],
        "query": "Top Telugu movie releases October 2nd"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.34,
      "serpapi_ms": 274.51,
      "serpapi_validation_ms": 0.91,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 1253.71,
      "total_realtime_ms": 1561.0
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "Sigma storm movie release on October 2",
        "domain": "facebook.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "No Postponement! Adarsha Kutumbam To Release On ...",
        "domain": "thehansindia.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Aali Mothi Shahani (2026) - Cast, Reviews & Showtimes",
        "domain": "district.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Telugu movies releasing this week|ఈ వారం థియేటర్లలో వచ్చే ...",
        "domain": "prabhanews.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Uttama Villain to release on Oct 2? | Telugu Movie News",
        "domain": "timesofindia.indiatimes.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## Recently movie releases latest
```json
{
  "query": "Recently movie releases latest",
  "elapsed_ms": 2711.54,
  "response": {
    "type": "done",
    "turn_id": "TURN-0007",
    "reply": "సినిమాల గురించి అడుగుతున్నావు — నేను వెండితెర మీద ఎప్పుడు ఎగురుతానని చూస్తున్నావు కదా? ఈ వారం ఓటీటీలో 'ఖాకీ: ది బెంగాల్ చాప్టర్' వస్తోంది, అనామి సినిమాకు కూడా కొత్త విడుదల తేదీ ఇచ్చారు.",
    "emotion": "neutral",
    "avatar_emotion": "Talking",
    "language": "te",
    "mode": "normal"
  },
  "trace": {
    "request_id": "d5dcd31ddaea",
    "intent": "movie:release",
    "original": "Recently movie releases latest",
    "structured_intent": {
      "original_text": "Recently movie releases latest",
      "normalized_text": "Recently movie releases latest",
      "entity": "Recently",
      "entity_type": "movie",
      "topic": "movie",
      "metric": "release",
      "timeframe": "latest",
      "location": "",
      "language": "en",
      "search_query": "Recently movie releases latest",
      "requires_realtime": true,
      "explicit_dates": [],
      "entity_aliases": [
        "Recently"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.35
    },
    "entity": "Recently",
    "query": "Recently movie releases latest",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 103.26,
          "parse_ms": 0.75
        },
        "rejected": [],
        "query": "Recently movie releases latest"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.34,
      "serpapi_ms": 105.61,
      "serpapi_validation_ms": 0.67,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 2051.39,
      "total_realtime_ms": 2583.13
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "New movie releases Latest News",
        "domain": "filmfare.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Upcoming Hindi Bollywood Movies 2026",
        "domain": "in.bookmyshow.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Here's your weekly update of new OTT and movie releases",
        "domain": "lifestyleasia.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "New Movies Release and Discussion Thread | February ...",
        "domain": "reddit.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Upcoming Movies in Barhi 2026 — Release Dates & Trailers",
        "domain": "district.in",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## What is Apple's stock price?
```json
{
  "query": "What is Apple's stock price?",
  "elapsed_ms": 3048.67,
  "response": {
    "type": "done",
    "turn_id": "TURN-0008",
    "reply": "Apple's stock price was quoted at USD 333.69 when the market closed on October 2.",
    "emotion": "thinking",
    "avatar_emotion": "curious",
    "language": "en",
    "mode": "normal"
  },
  "trace": {
    "request_id": "472117746b21",
    "intent": "price:price",
    "original": "What is Apple's stock price?",
    "structured_intent": {
      "original_text": "What is Apple's stock price?",
      "normalized_text": "What is Apple's stock price?",
      "entity": "Apple's",
      "entity_type": "company",
      "topic": "price",
      "metric": "price",
      "timeframe": "",
      "location": "",
      "language": "en",
      "search_query": "Apple's stock price",
      "requires_realtime": true,
      "explicit_dates": [],
      "entity_aliases": [
        "Apple's"
      ],
      "reason": "current_topic",
      "entity_confidence": 0.5
    },
    "entity": "Apple's",
    "query": "Apple's stock price",
    "status": "SUCCESS",
    "provider": "serpapi",
    "cache_hit": false,
    "sources": 5,
    "attempts": [
      {
        "provider": "serpapi",
        "status": "SUCCESS",
        "reason": "",
        "results": 5,
        "usable": 5,
        "candidates": 5,
        "provider_timings": {
          "http_ms": 1460.92,
          "parse_ms": 1.62
        },
        "rejected": [],
        "query": "Apple's stock price"
      }
    ],
    "timings": {
      "query_understanding_ms": 0.4,
      "serpapi_ms": 1465.8,
      "serpapi_validation_ms": 1.47,
      "ddg_ms": 0.0,
      "ddg_validation_ms": 0.0,
      "extraction_ms": 0.0,
      "gemini_ms": 1333.72,
      "total_realtime_ms": 2912.71
    },
    "answer_status": "SUCCESS",
    "final_evidence": [
      {
        "title": "AAPL NASDAQ stock price",
        "domain": "google.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Apple Inc",
        "domain": "en.wikipedia.org",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Apple (AAPL) Stock Price Today, News, Chart, Earnings",
        "domain": "coinbase.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "Apple Inc. (AAPL.TO) Stock Price, News, Quote & History",
        "domain": "ca.finance.yahoo.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      },
      {
        "title": "AAPL Stock Price | Analyst Target 334.87 & Moderate Buy ...",
        "domain": "etoro.com",
        "confidence": "unknown",
        "source_quality": "UNKNOWN",
        "claims": []
      }
    ]
  }
}
```

## Gemini invocation logs
13:00:30 gemini     [REALTIME_CONTEXT] request_id=fdf140dbba23 evidence_results=5 context_chars=2937 gemini_called=true
13:00:50 gemini     [REALTIME_CONTEXT] request_id=7710c15ce94a evidence_results=5 context_chars=2889 gemini_called=true
13:00:54 gemini     [REALTIME_CONTEXT] request_id=72ce453f41fa evidence_results=5 context_chars=2702 gemini_called=true
13:00:56 gemini     [REALTIME_CONTEXT] request_id=48c56f7ea6c9 evidence_results=3 context_chars=2709 gemini_called=true
13:00:58 gemini     [REALTIME_CONTEXT] request_id=2fb7a2fb3691 evidence_results=5 context_chars=2668 gemini_called=true
13:01:00 gemini     [REALTIME_CONTEXT] request_id=d719afe10bab evidence_results=5 context_chars=2974 gemini_called=true
13:01:02 gemini     [REALTIME_CONTEXT] request_id=d5dcd31ddaea evidence_results=5 context_chars=2821 gemini_called=true
13:01:06 gemini     [REALTIME_CONTEXT] request_id=472117746b21 evidence_results=5 context_chars=2694 gemini_called=true