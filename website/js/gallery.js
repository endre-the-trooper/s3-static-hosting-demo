// Lists the images in an S3 "folder" and shows them on the page.
// The format ("jpg" or "png") comes from <body data-format="...">.
//
// How it finds the images: it asks the S3 REST API to list the objects under
// img/<format>/, then renders an <img> for each one. Listing works on the
// deployed S3 site (not when opened from a local file or localhost).

(function () {
  "use strict";

  var format = document.body.dataset.format;
  var prefix = "img/" + format + "/";
  var grid = document.getElementById("gallery");
  var status = document.getElementById("gallery-status");

  function setStatus(text) {
    status.textContent = text;
  }

  // Only the deployed S3 website endpoint can list the bucket.
  var host = location.hostname;
  if (!host.endsWith(".amazonaws.com")) {
    setStatus("Image listing only works on the deployed S3 website.");
    return;
  }

  // Derive bucket name and region from the S3 website hostname, e.g.
  // my-bucket.s3-website-us-east-1.amazonaws.com
  var bucket = host.split(".")[0];
  var match = host.match(/s3-website[.-]([^.]+)\.amazonaws\.com/);
  var region = match ? match[1] : "us-east-1";
  var listUrl =
    "https://" + bucket + ".s3." + region + ".amazonaws.com/" +
    "?list-type=2&prefix=" + encodeURIComponent(prefix);

  setStatus("Loading images ...");
  fetch(listUrl)
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.text();
    })
    .then(function (xmlText) {
      var xml = new DOMParser().parseFromString(xmlText, "application/xml");
      var keys = Array.prototype.map.call(
        xml.getElementsByTagName("Key"),
        function (node) { return node.textContent; }
      );
      // Drop the "folder" marker key (ends with "/").
      var images = keys.filter(function (key) { return !key.endsWith("/"); });

      if (images.length === 0) {
        setStatus("No " + format.toUpperCase() + " images yet.");
        return;
      }

      setStatus(images.length + " image(s):");
      images.forEach(function (key) {
        var img = document.createElement("img");
        img.src = key;            // relative to the site root, e.g. img/jpg/x.jpg
        img.alt = key;
        img.loading = "lazy";
        grid.appendChild(img);
      });
    })
    .catch(function (error) {
      setStatus("Could not load images: " + error.message);
    });
})();
