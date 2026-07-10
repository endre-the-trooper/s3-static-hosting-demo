// "Upload JPG" panel: send a JPG's URL to the upload Lambda's Function URL.
//
// The Function URL is not known at build time, so deploy.py writes it into a
// config.json object at the bucket root. We fetch that once, then POST the
// user's URL to it. The Lambda downloads the image and drops it into img/jpg/,
// which the existing pipeline converts to PNG.
//
// Uploading only works on the deployed S3 website (config.json and the Lambda
// don't exist when the page is opened locally).

(function () {
  "use strict";

  var toggle = document.getElementById("upload-toggle");
  var panel = document.getElementById("upload-panel");
  var input = document.getElementById("upload-url");
  var submit = document.getElementById("upload-submit");
  var status = document.getElementById("upload-status");

  if (!toggle || !panel || !input || !submit || !status) return;

  function setStatus(text) {
    status.textContent = text;
  }

  // Reveal / hide the URL field.
  toggle.addEventListener("click", function () {
    var open = panel.hasAttribute("hidden");
    if (open) {
      panel.removeAttribute("hidden");
      input.focus();
    } else {
      panel.setAttribute("hidden", "");
    }
    toggle.setAttribute("aria-expanded", String(open));
  });

  // Cache the Function URL after the first lookup.
  var uploadUrlPromise = null;
  function getUploadUrl() {
    if (!uploadUrlPromise) {
      uploadUrlPromise = fetch("config.json")
        .then(function (response) {
          if (!response.ok) throw new Error("HTTP " + response.status);
          return response.json();
        })
        .then(function (config) {
          if (!config.uploadUrl) throw new Error("no uploadUrl in config.json");
          return config.uploadUrl;
        });
    }
    return uploadUrlPromise;
  }

  function upload() {
    var url = input.value.trim();
    if (!url) {
      setStatus("Please paste the link to a JPG image first.");
      return;
    }
    if (!/^https?:\/\//i.test(url)) {
      setStatus("The link must start with http:// or https://.");
      return;
    }

    submit.disabled = true;
    setStatus("Uploading ...");

    getUploadUrl()
      .then(function (endpoint) {
        return fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: url }),
        });
      })
      .then(function (response) {
        return response.json().then(function (body) {
          return { ok: response.ok, body: body };
        });
      })
      .then(function (result) {
        var message = (result.body && result.body.message) || "Unexpected response.";
        setStatus(message);
        if (result.ok) input.value = "";
      })
      .catch(function (error) {
        setStatus(
          "Could not upload: " + error.message +
          " (uploading only works on the deployed S3 website)."
        );
      })
      .then(function () {
        submit.disabled = false;
      });
  }

  submit.addEventListener("click", upload);
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter") upload();
  });
})();
