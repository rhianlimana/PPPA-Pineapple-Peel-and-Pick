const express = require('express');
const bcrypt = require('bcryptjs');
const bodyParser = require('body-parser');
const session = require('express-session');
const fs = require('fs');
const path = require('path');
const concurrently = require('concurrently');

const app = express();
const PORT = 3000;

// Function to read users from the JSON file
const getUsers = () => {
  const data = fs.readFileSync(path.join(__dirname, 'users.json'), 'utf-8');
  return JSON.parse(data);
};

// Middleware
app.use(bodyParser.urlencoded({ extended: false }));
app.use(bodyParser.json()); // ✅ Needed for JSON POST requests (e.g., fetch)
app.use(express.static(path.join(__dirname, 'public')));
app.use(session({
  secret: 'supersecretkey',
  resave: false,
  saveUninitialized: true
}));

// Middleware to check login
function isLoggedIn(req, res, next) {
  if (req.session.user) next();
  else res.redirect('/login');
}

// Middleware to check admin role
function isAdmin(req, res, next) {
  if (req.session.role === 'admin') next();
  else res.send('Access denied. <a href="/home">Go back</a>');
}

// Routes
app.get('/', (req, res) => res.redirect('/login'));

app.get('/register', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'register.html'));
});

app.post('/register', async (req, res) => {
  const { username, email, password } = req.body;
  const users = getUsers();

  const existingUser = users.find(u => u.username === username || u.email === email);
  if (existingUser) {
    return res.send(`
      <html>
        <head>
          <script>
            alert('Username or Email already exists.');
            window.location.href = '/register';
          </script>
        </head>
        <body></body>
      </html>
    `);
  }

  const hashed = await bcrypt.hash(password, 10);
  const newUser = { username, email, password: hashed, role: 'user' };
  users.push(newUser);
  fs.writeFileSync('users.json', JSON.stringify(users, null, 2));

  res.send(`
    <html>
      <head>
        <script>
          alert('Registered successfully!');
          window.location.href = '/login';
        </script>
      </head>
      <body></body>
    </html>
  `);
});

app.get('/login', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'login.html'));
});

app.post('/login', async (req, res) => {
  const users = getUsers();
  const { identifier, password } = req.body;

  const user = users.find(u => u.username === identifier || u.email === identifier);
  if (!user) {
    return res.send('<script>alert("No such user."); window.location.href = "/login";</script>');
  }

  const match = await bcrypt.compare(password, user.password);
  if (match) {
    req.session.user = user.username;
    req.session.role = user.role;
    res.redirect('/home');
  } else {
    res.send('<script>alert("Wrong password."); window.location.href = "/login";</script>');
  }
});

app.get('/home', isLoggedIn, (req, res) => {
  const { role } = req.session;
  console.log('Role at /home route:', role);
  const filePath = role === 'admin' 
    ? path.join(__dirname, 'public', 'admin.html') 
    : path.join(__dirname, 'public', 'home.html');

  console.log('Serving file from path:', filePath);
  if (fs.existsSync(filePath)) {
    res.sendFile(filePath);
  } else {
    res.status(404).send(`File not found: ${filePath}`);
  }
});

// ✅ Serve the static `accounts.html` file
app.get('/accounts', isLoggedIn, isAdmin, (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'accounts.html'));
});

// ✅ Serve JSON list of users (for JavaScript table)
app.get('/api/users', isLoggedIn, isAdmin, (req, res) => {
  const users = getUsers();
  const usersWithoutPassword = users.map(({ password, ...rest }) => rest);
  res.json(usersWithoutPassword);
});

// ✅ Support both form and JSON requests to update role
app.post('/api/change-role/:username', isLoggedIn, isAdmin, (req, res) => {
  const { username } = req.params;
  const role = req.body.role;

  const users = getUsers();
  const user = users.find(u => u.username === username);

  if (!user) return res.status(404).send('User not found.');

  user.role = role;
  fs.writeFileSync('users.json', JSON.stringify(users, null, 2));

  if (req.headers['content-type'] === 'application/json') {
    res.json({ message: 'Role updated' });
  } else {
    res.redirect('/accounts');
  }
});

// API for deleting a user
app.post('/api/delete/:username', isLoggedIn, isAdmin, (req, res) => {
  const { username } = req.params;
  const users = getUsers();
  const userIndex = users.findIndex(u => u.username === username);

  if (userIndex === -1) return res.status(404).send('User not found.');

  users.splice(userIndex, 1);
  fs.writeFileSync('users.json', JSON.stringify(users, null, 2));
  res.redirect('/accounts');
});

// Add a route to provide session data
app.get('/api/session', isLoggedIn, (req, res) => {
  res.json({ username: req.session.user, role: req.session.role });
});

app.get('/logout', (req, res) => {
  req.session.destroy(() => {
    res.send(`
      <html>
        <head>
          <script>
            alert('You have logged out successfully.');
            window.location.href = '/login';
          </script>
        </head>
        <body></body>
      </html>
    `);
  });
});

// Additional route to trigger both apps running concurrently
app.get('/start-python', (req, res) => {
  const { exec } = require('child_process');
  exec('python app.py', (err, stdout, stderr) => {
    if (err) {
      console.error('Error running Python app:', stderr);
      return res.status(500).send('Error starting Python app');
    }
    console.log('Python app output:', stdout);
    res.send('Python app started successfully');
  });
});

app.listen(PORT, () => {
  console.log(`Server running on http://localhost:${PORT}`);
});
